"""Checks any blueprint (from Claude or the rules) against the catalog, then adds what the page
needs to draw it. Claude can choose and explain parts; it can't invent one or upgrade a tag."""
from __future__ import annotations

from . import catalog, rules

MUST = ("trust_layer", "data_360")


def _text(v, limit=400) -> str:
    return " ".join(str(v or "").split())[:limit]


def _tag(v, ceiling="Fact") -> str:
    v = v if v in catalog.TAGS else "Assumption"
    if ceiling != "Fact" and v == "Fact":
        return "Assumption"  # only catalog Facts may be called Facts
    return v


def clean(bp: dict, answers: dict) -> dict:
    cat = catalog.components()
    seen, comps = set(), []
    for c in bp.get("components") or []:
        i = c.get("id")
        if i not in cat or i in seen:
            continue
        seen.add(i)
        try:
            ph = max(1, min(3, int(c.get("phase") or 1)))
        except (TypeError, ValueError):
            ph = 1
        comps.append({"id": i, "why": _text(c.get("why"), 220) or rules.why(i, answers),
                      "tag": _tag(c.get("tag"), cat[i]["tag"]), "phase": ph})
    for i in MUST:
        if i not in seen:
            comps.append({"id": i, "why": rules.why(i, answers), "tag": cat[i]["tag"], "phase": 1})
            seen.add(i)
    if not any(cat[c["id"]]["layer"] == "agents" and c["id"].startswith("agentforce_") for c in comps):
        comps.append({"id": "agentforce_sales", "why": rules.why("agentforce_sales", answers), "tag": "Fact", "phase": 1})
    ra = bp.get("riskiest_assumption") or {}
    fallback = rules.riskiest(answers)
    return {
        "headline": _text(bp.get("headline"), 240),
        "analogy": _text(bp.get("analogy"), 300),
        "summary": _text(bp.get("summary"), 600),
        "reply": _text(bp.get("reply"), 600),
        "components": comps[:24],
        "riskiest_assumption": {k: _text(ra.get(k), 300) or fallback[k] for k in ("text", "why", "test", "pass_criterion")},
        "phases": [{k: _text(p.get(k), 240) for k in ("name", "duration", "scope")} for p in (bp.get("phases") or [])[:5]],
        "outcomes": [{"metric": _text(o.get("metric"), 160), "target": _text(o.get("target"), 160),
                      "tag": "Synthetic" if o.get("tag") == "Synthetic" else "Assumption"}
                     for o in (bp.get("outcomes") or [])[:4]],
        "trust_controls": [{"control": _text(t.get("control"), 200), "tag": _tag(t.get("tag"))}
                           for t in (bp.get("trust_controls") or [])[:6]],
        "open_questions": [_text(q, 200) for q in (bp.get("open_questions") or [])[:5]],
    }


def enrich(bp: dict, answers: dict) -> dict:
    """Add names, layers, crew, sources and arrows for the page."""
    cat, data = catalog.components(), catalog.load()
    crew = {l["key"]: l["crew"] for l in data["layers"]}
    present = {c["id"] for c in bp["components"]}
    plat = rules.WAREHOUSE.get(answers.get("platform") or "")
    for c in bp["components"]:
        meta = cat[c["id"]]
        c.update({"name": meta["name"], "layer": meta["layer"], "does": meta["does"],
                  "crew": crew[meta["layer"]], "source": meta.get("source"), "claim": meta.get("claim")})
        if c["id"] == "warehouse" and plat:
            c["name"] = plat
    flows = [f for f in data["flows"] if f[0] in present and f[1] in present]
    agents = [c["id"] for c in bp["components"] if c["id"].startswith("agentforce_")]
    linked = {f[0] for f in flows}
    for c in bp["components"]:  # any channel without an arrow goes to the first agent
        if c["layer"] == "channels" and c["id"] not in linked and c["id"] not in ("slack", "tableau_next") and agents:
            flows.append([c["id"], agents[0]])
    for crm in ("crm_single", "crm_multi"):
        if crm in present:
            flows.append([crm, "data_360"])
    if "mulesoft" in present and agents:
        flows.append([agents[0], "mulesoft"])
    bp["flows"] = flows
    bp["layers"] = data["layers"]
    return bp


MIN_PARTS = 8


def repair(bp: dict, answers: dict) -> dict:
    """Claude sometimes returns a thin design (a few parts, an empty headline or targets), though
    the JSON is valid. Fill only the gaps from the crew's rules, so the page always draws a whole
    blueprint; Claude's own parts, text and tags are kept. bp["repaired"] lists what was filled."""
    base, fixed = rules.blueprint(answers), []
    have = {c["id"] for c in bp["components"]}
    if len(have) < MIN_PARTS:
        cat = catalog.components()
        for i, ph in rules.pick(answers).items():
            if i not in have and len(bp["components"]) < 24:
                bp["components"].append({"id": i, "why": rules.why(i, answers), "tag": cat[i]["tag"], "phase": ph})
                have.add(i)
        fixed.append("components")
    for k in ("headline", "analogy", "summary", "reply"):
        if not bp.get(k):
            bp[k] = _text(base.get(k), 600)
            fixed.append(k)
    if not bp["phases"] or not all(p.get("name") and p.get("scope") for p in bp["phases"]):
        bp["phases"] = [{k: _text(p.get(k), 240) for k in ("name", "duration", "scope")} for p in base["phases"]]
        fixed.append("phases")
    if not bp["outcomes"] or not all(o.get("metric") and o.get("target") for o in bp["outcomes"]):
        bp["outcomes"] = [{"metric": _text(o.get("metric"), 160), "target": _text(o.get("target"), 160),
                           "tag": "Assumption"} for o in base.get("outcomes") or []][:4]
        fixed.append("outcomes")
    for k in ("trust_controls", "open_questions"):
        if not bp[k]:
            bp[k] = base.get(k) or []
            fixed.append(k)
    if fixed:
        bp["repaired"] = fixed
    return bp


def finish(bp: dict, answers: dict) -> dict:
    return enrich(repair(clean(bp, answers), answers), answers)


def preview(answers: dict) -> dict:
    return finish(rules.blueprint(answers), answers)
