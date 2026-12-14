import pytest
from fastapi.testclient import TestClient

from configurator import catalog, guard
from server import app as appmod

SP = catalog.load()["examples"]["sp_global"]["answers"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for k in ("SF_MY_DOMAIN", "SF_CLIENT_ID", "SF_CLIENT_SECRET", "SF_AGENT_ID", "STUDIO_SF_ORG", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STUDIO_MODE", "org")
    guard.reset()
    appmod._saved.clear()
    yield


c = TestClient(appmod.app)


def test_page_and_config():
    assert c.get("/").status_code == 200
    cfg = c.get("/api/config").json()
    assert cfg["available"]["offline"] and not cfg["available"]["org"]
    assert len(cfg["questions"]) == 9


def test_design_falls_back_to_offline_and_can_be_shared():
    r = c.post("/api/design", json={"answers": SP, "notes": "hi"}).json()
    assert r["mode"] == "offline" and r["blueprint"]["components"]
    got = c.get(f"/api/blueprint/{r['key']}").json()
    assert got["blueprint"]["headline"] == r["blueprint"]["headline"]
    assert c.get(f"/b/{r['key']}").status_code == 200


def test_change_without_ai_keeps_the_design():
    r = c.post("/api/design", json={"answers": SP}).json()
    ch = c.post("/api/change", json={"key": r["key"], "change": "no Snowflake"}).json()
    assert "can't apply changes" in ch["blueprint"]["reply"]
    assert c.post("/api/change", json={"key": "nope", "change": "x"}).status_code == 404


def test_design_needs_an_outcome():
    assert c.post("/api/design", json={"answers": {}}).status_code == 400


def test_honeypot_and_caps_use_rules(monkeypatch):
    calls = []
    monkeypatch.setattr(appmod, "chain", lambda m: calls.append(m) or ["offline"])
    c.post("/api/design", json={"answers": SP, "website": "spam"})
    monkeypatch.setenv("STUDIO_PER_IP_HOUR", "1")
    first = c.post("/api/design", json={"answers": SP}).json()
    second = c.post("/api/design", json={"answers": SP}).json()
    assert first["notice"] == "" and "limit" in second["notice"]
    monkeypatch.setenv("STUDIO_AI_OFF", "1")
    assert "switched off" in c.post("/api/design", json={"answers": SP}).json()["notice"]


def test_agent_path_reads_the_blueprint_back(monkeypatch):
    """org path: the agent turn runs, then the saved record is read by key."""
    bp = {"headline": "Claude's design", "reply": "Done.", "components": [{"id": "voice", "why": "w", "tag": "Fact", "phase": 2}]}

    class FakeAgent:
        def start(self): return {"session_id": "s1", "greeting": ""}
        def send(self, sid, seq, text):
            assert text.startswith("BLUEPRINT REQUEST") and "mode: design" in text
            return "The tool returned an empty result, so I won't relay it."  # a planner refusal

    class FakeApex:
        def fetch(self, key): return {"key": key, "mode": "CLAUDE", "version": 1, "blueprint": __import__("json").dumps(bp)}

    monkeypatch.setattr(appmod, "chain", lambda m: ["org", "offline"])
    monkeypatch.setattr(appmod, "client", lambda k: FakeAgent() if k == "org" else FakeApex())
    r = c.post("/api/design", json={"answers": SP}).json()
    assert r["mode"] == "org" and r["blueprint"]["headline"] == "Claude's design"
    v = next(x for x in r["blueprint"]["components"] if x["id"] == "voice")
    assert v["tag"] == "Assumption"  # Claude can't upgrade a catalog Assumption
    # the chat shows Claude's reply from the record, never the agent's planner text
    assert r["blueprint"]["reply"] == "Done." and "agent_said" not in r["blueprint"]


def test_agent_that_skips_the_action_falls_back(monkeypatch):
    class FakeAgent:
        def start(self): return {"session_id": "s1", "greeting": ""}
        def send(self, sid, seq, text): return "I can't help with that."

    class FakeApex:
        def fetch(self, key): return {}

    monkeypatch.setattr(appmod, "chain", lambda m: ["org", "offline"])
    monkeypatch.setattr(appmod, "client", lambda k: FakeAgent() if k == "org" else FakeApex())
    r = c.post("/api/design", json={"answers": SP}).json()
    assert r["mode"] == "offline" and r["fell_back"] == ["org: RuntimeError"]


def test_share_link_survives_a_restart(monkeypatch):
    """Not in memory: read it back from Salesforce by key."""
    import json
    bp = {"headline": "Saved in Salesforce", "components": [{"id": "data_360", "why": "w", "tag": "Fact", "phase": 1}]}

    class FakeApex:
        def fetch(self, key):
            return {"key": key, "mode": "CLAUDE", "version": 2, "blueprint": json.dumps(bp),
                    "answers": json.dumps({"outcome": ["pipeline"], "evil": 1})}

    monkeypatch.setattr(appmod, "available", lambda: {"org": False, "cli": False, "apex": True, "direct": False, "offline": True})
    monkeypatch.setattr(appmod, "client", lambda k: FakeApex())
    r = c.get("/api/blueprint/abcd-1234-efgh").json()
    assert r["blueprint"]["headline"] == "Saved in Salesforce" and r["answers"] == {"outcome": ["pipeline"]}
    assert c.get("/api/blueprint/bad!key").status_code == 404


def _wait(jid):
    import time
    for _ in range(100):
        r = c.get(f"/api/job/{jid}")
        if r.status_code != 200 or r.json()["state"] == "done":
            return r
        time.sleep(0.05)
    raise AssertionError("job never finished")


def test_design_and_change_run_as_jobs():
    start = c.post("/api/design/start", json={"answers": SP})
    assert start.status_code == 202
    r = _wait(start.json()["job"]).json()["result"]
    assert r["mode"] == "offline" and r["blueprint"]["components"]
    ch = c.post("/api/change/start", json={"key": r["key"], "change": "no Snowflake"}).json()
    assert "can't apply changes" in _wait(ch["job"]).json()["result"]["blueprint"]["reply"]


def test_job_errors_keep_their_status():
    bad = c.post("/api/design/start", json={"answers": {}}).json()
    assert _wait(bad["job"]).status_code == 400
    gone = c.post("/api/change/start", json={"key": "nope", "change": "x"}).json()
    assert _wait(gone["job"]).status_code == 404
    assert c.get("/api/job/unknown").status_code == 404
