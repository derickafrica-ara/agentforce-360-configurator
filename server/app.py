"""Blueprint Studio: the page and its small backend.

    make run                  # http://localhost:8020, best available path
    make run MODE=offline     # rules only, no network

The browser never holds a secret and never talks to Salesforce or Claude directly. Paths, best
first (each falls to the next on failure):

    org      Agent API -> Agentforce agent -> Apex action -> Named Credential -> Claude   (Heroku)
    cli      sf agent preview -> the same agent, with the laptop's sf login               (laptop)
    apex     Apex REST -> the same Apex service, skipping the agent's reasoning step
    direct   this server -> Claude API (laptop backup)
    offline  the crew's rules, no network (can't fail)
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from configurator import blueprint as bpmod
from configurator import catalog, design, guard, rules
from configurator.salesforce import AgentApi, AgentCli, ApexRest

log = logging.getLogger("studio")
WEB = Path(__file__).resolve().parent.parent / "web"
ORDER = ["org", "cli", "apex", "direct", "offline"]
MAX_SAVED = 500

app = FastAPI(title="Agentforce 360 Blueprint Studio", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=WEB), name="static")

_saved: "OrderedDict[str, dict]" = OrderedDict()
_clients: dict = {}


def client(kind: str):
    if kind not in _clients:
        _clients[kind] = {"org": AgentApi, "cli": AgentCli, "apex": ApexRest}[kind]()
    return _clients[kind]


def available() -> dict:
    return {
        "org": AgentApi.configured(),
        "cli": AgentCli.configured() and os.environ.get("STUDIO_CLI", "1") != "0",
        "apex": ApexRest.configured() and os.environ.get("STUDIO_APEX", "1") != "0",
        "direct": bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("STUDIO_DIRECT") == "1"),
        "offline": True,
    }


def chain(preferred: str | None) -> list[str]:
    avail = available()
    preferred = preferred if preferred in ORDER else os.environ.get("STUDIO_MODE", "org")
    start = ORDER.index(preferred) if preferred in ORDER else 0
    return [m for m in ORDER[start:] if avail[m]]


def visitor_ip(req: Request) -> str:
    fwd = req.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else (req.client.host if req.client else "?")) or "?"


def save(key: str, rec: dict) -> None:
    _saved[key] = rec
    _saved.move_to_end(key)
    while len(_saved) > MAX_SAVED:
        _saved.popitem(last=False)


def from_record(rec: dict) -> dict:
    """An Apex record (or REST reply) -> the blueprint dict Claude wrote."""
    if not rec or not rec.get("blueprint"):
        raise RuntimeError("no blueprint saved" + (f": {rec.get('error')}" if rec and rec.get("error") else ""))
    if rec.get("mode") != "CLAUDE":
        raise RuntimeError(f"Apex could not reach Claude: {(rec.get('error') or '')[:120]}")
    bp = rec["blueprint"]
    return json.loads(bp) if isinstance(bp, str) else bp


def agent_turn(kind: str, s: dict, text: str, version_before: int) -> tuple[dict, str]:
    """One turn with the Agentforce agent; the blueprint is read back from Salesforce by key,
    so we never depend on the agent copying JSON into its chat reply."""
    c = client(kind)
    sess = s.get(f"{kind}_session")
    if not sess:
        sess = c.start()["session_id"]
        s[f"{kind}_session"] = sess
    if kind == "org":
        s["seq"] = s.get("seq", 0) + 1
        said = c.send(sess, s["seq"], text)
    else:
        said = c.send(sess, text)
    rec = client("apex").fetch(s["key"])
    if int(rec.get("version") or 0) <= version_before:
        raise RuntimeError("the agent did not run the blueprint action")
    return from_record(rec), said


def run(s: dict, mode_pref: str | None, allowed: bool, change: str = "") -> dict:
    """Try each path in order; return the finished blueprint and how it was made."""
    t0, errors = time.time(), []
    answers, notes, current = s["answers"], s.get("notes", ""), s.get("blueprint")
    modes = chain(mode_pref) if allowed else ["offline"]
    for mode in modes:
        try:
            said = ""
            if mode in ("org", "cli"):
                text = design.request_text(s["key"], "refine" if change else "design", answers, notes, change)
                raw, said = agent_turn(mode, s, text, s.get("version", 0))
            elif mode == "apex":
                text = design.request_text(s["key"], "refine" if change else "design", answers, notes, change)
                raw = from_record(client("apex").design(text))
            elif mode == "direct":
                raw = design.direct(answers, notes, current if change else None, change)
            else:
                if change and current:
                    raw = dict(current)
                    raw["reply"] = ("I can't apply changes without live AI. Change an answer in the interview "
                                    "and I'll redraw the blueprint from the crew's rules.")
                else:
                    raw = rules.blueprint(answers)
            bp = bpmod.finish(raw, answers)
            if bp.get("repaired") and mode != "offline":
                log.warning("%s returned a thin blueprint (%d parts from Claude); filled from rules: %s",
                            mode, len(raw.get("components") or []), ", ".join(bp["repaired"]))
            if said:
                log.info("%s agent said: %s", mode, said.strip()[:300])  # audit only; the page shows Claude's reply
            s["version"] = s.get("version", 0) + 1
            return {"blueprint": bp, "mode": mode, "fell_back": errors,
                    "elapsed_ms": int((time.time() - t0) * 1000)}
        except Exception as e:  # noqa: BLE001 - fall down the chain, record why
            log.warning("%s failed: %s", mode, e)
            errors.append(f"{mode}: {type(e).__name__}")
            if mode in ("org", "cli"):
                s.pop(f"{mode}_session", None)
    raise HTTPException(503, "no path answered")


class Answers(BaseModel):
    answers: dict = Field(default_factory=dict)


class DesignReq(BaseModel):
    answers: dict = Field(default_factory=dict)
    notes: str = ""
    mode: str | None = None
    website: str = ""  # honeypot: people never see this field


class ChangeReq(BaseModel):
    key: str
    change: str
    mode: str | None = None


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/b/{key}")
def shared(key: str):
    return FileResponse(WEB / "index.html")


@app.get("/api/config")
def config():
    data = catalog.load()
    return {"questions": data["questions"], "layers": data["layers"], "examples": data["examples"],
            "available": available(), "default": os.environ.get("STUDIO_MODE", "org"),
            "ai_off": guard.ai_off()}


@app.get("/api/status")
def status():
    return {"available": available(), "default": os.environ.get("STUDIO_MODE", "org"), **guard.usage(),
            "ai_off": guard.ai_off(), "saved": len(_saved)}


@app.post("/api/preview")
def preview(req: Answers):
    return bpmod.preview(design.clean_answers(req.answers))


def do_design(req: DesignReq, ip: str) -> dict:
    answers = design.clean_answers(req.answers)
    if not answers.get("outcome"):
        raise HTTPException(400, "pick at least one outcome")
    allowed, notice = (False, "") if req.website else guard.admit(ip)
    key = str(uuid.uuid4())
    s = {"key": key, "answers": answers, "notes": design.tidy(req.notes), "version": 0, "changes": 0}
    out = run(s, req.mode, allowed)
    s["blueprint"] = out["blueprint"]
    save(key, s)
    return {"key": key, "notice": notice, **out}


def do_change(req: ChangeReq, ip: str) -> dict:
    s = _saved.get(req.key) or from_org(req.key)
    if not s:
        raise HTTPException(404, "That blueprint has expired. Start a new one.")
    text = design.tidy(req.change)
    if not text:
        raise HTTPException(400, "empty change")
    allowed, notice = guard.admit(ip)
    if allowed and s["changes"] >= int(os.environ.get("STUDIO_CHANGES_PER_BLUEPRINT", 5)):
        allowed, notice = False, "This blueprint has reached its change limit. Start a new one to keep going."
    out = run(s, req.mode, allowed, change=text)
    s["changes"] += 1
    s["blueprint"] = out["blueprint"]
    save(req.key, s)
    return {"key": req.key, "notice": notice, **out}


@app.post("/api/design")
def design_ep(req: DesignReq, request: Request):
    return do_design(req, visitor_ip(request))


@app.post("/api/change")
def change_ep(req: ChangeReq, request: Request):
    return do_change(req, visitor_ip(request))


# Jobs: a design takes 20 to 35 s, longer than Heroku's 30 s router limit. The page starts a
# job, gets its id at once, and polls /api/job/{id} every couple of seconds. One web process
# (Procfile --workers 1), so the jobs live in this dict.
_jobs: "OrderedDict[str, dict]" = OrderedDict()
_jobs_lock = threading.Lock()
MAX_JOBS = 200


def start_job(fn, *args) -> dict:
    jid = uuid.uuid4().hex
    with _jobs_lock:
        _jobs[jid] = {"state": "running", "started": time.time()}
        while len(_jobs) > MAX_JOBS:
            _jobs.popitem(last=False)

    def work():
        try:
            res = {"state": "done", "result": fn(*args)}
        except HTTPException as e:
            res = {"state": "error", "status": e.status_code, "detail": e.detail}
        except Exception as e:  # noqa: BLE001 - reported to the page, logged here
            log.exception("job failed")
            res = {"state": "error", "status": 500, "detail": f"{type(e).__name__}"}
        with _jobs_lock:
            _jobs[jid] = res
    threading.Thread(target=work, daemon=True).start()
    return {"job": jid}


@app.post("/api/design/start", status_code=202)
def design_start(req: DesignReq, request: Request):
    return start_job(do_design, req, visitor_ip(request))


@app.post("/api/change/start", status_code=202)
def change_start(req: ChangeReq, request: Request):
    return start_job(do_change, req, visitor_ip(request))


@app.get("/api/job/{jid}")
def job(jid: str):
    with _jobs_lock:
        j = _jobs.get(jid)
    if not j:
        raise HTTPException(404, "That request expired. Please try again.")
    if j["state"] == "error":
        raise HTTPException(j["status"], j["detail"])
    return j


def from_org(key: str) -> dict | None:
    """A share link after a restart: read the blueprint back from Salesforce by key."""
    if not available()["apex"] or not design.KEY_SHAPE.fullmatch(key):
        return None
    try:
        rec = client("apex").fetch(key)
        answers = design.clean_answers(json.loads(rec.get("answers") or "{}"))
        bp = bpmod.finish(from_record(rec), answers)
    except Exception as e:  # noqa: BLE001 - a missing link is just a 404
        log.warning("share link %s not found in org: %s", key, e)
        return None
    s = {"key": key, "answers": answers, "notes": "", "version": int(rec.get("version") or 1),
         "changes": 0, "blueprint": bp}
    save(key, s)
    return s


@app.get("/api/blueprint/{key}")
def get_bp(key: str):
    s = _saved.get(key) or from_org(key)
    if not s:
        raise HTTPException(404, "That blueprint has expired. Start a new one.")
    return {"key": key, "answers": s["answers"], "blueprint": s["blueprint"], "mode": "saved"}
