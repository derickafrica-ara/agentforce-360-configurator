"""The catalog, the interview and the blueprint schema, loaded from catalog/*.

The same data is generated into the BlueprintStudio static resource (scripts/build_resource.py)
so Apex and this server give Claude exactly the same parts, questions and rules.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
TAGS = ["Fact", "Assumption", "Synthetic"]

# Model settings for the Claude call, shared by Apex (via the static resource) and direct mode.
SETTINGS = {"model": "claude-opus-5-5", "effort": "low", "max_tokens": 6000, "timeout_ms": 110000}


@lru_cache(maxsize=1)
def load() -> dict:
    comp = yaml.safe_load((CATALOG / "components.yaml").read_text())
    qs = yaml.safe_load((CATALOG / "questions.yaml").read_text())
    return {
        "layers": comp["layers"],
        "components": comp["components"],
        "flows": comp["flows"],
        "questions": qs["questions"],
        "examples": qs["examples"],
        "system_prompt": (CATALOG / "system_prompt.md").read_text().strip(),
    }


def components() -> dict[str, dict]:
    return {c["id"]: c for c in load()["components"]}


def ids() -> list[str]:
    return [c["id"] for c in load()["components"]]


def questions() -> list[dict]:
    return load()["questions"]


def schema() -> dict:
    """JSON schema for Claude's structured output (output_config.format)."""
    s = lambda: {"type": "string"}  # noqa: E731
    tag = {"type": "string", "enum": TAGS}
    obj = lambda props: {"type": "object", "properties": props, "required": list(props),  # noqa: E731
                         "additionalProperties": False}
    return obj({
        "headline": s(),
        "analogy": s(),
        "summary": s(),
        "reply": s(),
        "components": {"type": "array", "items": obj({
            "id": {"type": "string", "enum": ids()},
            "why": s(),
            "tag": tag,
            "phase": {"type": "integer"},
        })},
        "riskiest_assumption": obj({"text": s(), "why": s(), "test": s(), "pass_criterion": s()}),
        "phases": {"type": "array", "items": obj({"name": s(), "duration": s(), "scope": s()})},
        "outcomes": {"type": "array", "items": obj({"metric": s(), "target": s(), "tag": tag})},
        "trust_controls": {"type": "array", "items": obj({"control": s(), "tag": tag})},
        "open_questions": {"type": "array", "items": s()},
    })


def catalog_for_prompt() -> list[dict]:
    """What Claude sees of each part: no URLs, just enough to choose well."""
    out = []
    for c in load()["components"]:
        row = {"id": c["id"], "name": c["name"], "layer": c["layer"], "does": c["does"], "tag": c["tag"]}
        if c.get("claim"):
            row["claim"] = c["claim"]
        out.append(row)
    return out


def labels(answers: dict) -> dict:
    """Answers with the option labels spelled out, which is what Claude reads."""
    out = {}
    for q in questions():
        v = answers.get(q["key"])
        if v is None:
            continue
        opts = {o["key"]: o["label"] for o in q["options"]}
        vals = v if isinstance(v, list) else [v]
        out[q["key"]] = [opts.get(x, x) for x in vals if x in opts]
    return out


def resource() -> dict:
    """The static resource payload for Apex."""
    return {
        "system_prompt": load()["system_prompt"],
        "catalog": catalog_for_prompt(),
        "questions": [{"key": q["key"], "options": {o["key"]: o["label"] for o in q["options"]}}
                      for q in questions()],
        "schema": schema(),
        "settings": SETTINGS,
    }


def resource_json() -> str:
    return json.dumps(resource(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"
