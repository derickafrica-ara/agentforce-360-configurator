"""The crew's rules: answers in, a complete blueprint out, with no AI and no network.

Used three ways: to redraw the live preview after every answer, to suggest a starting set
of parts to Claude, and as the offline answer if Salesforce and Claude can't be reached.
"""
from __future__ import annotations

from . import catalog

WAREHOUSE = {"snowflake": "Snowflake", "databricks": "Databricks", "bigquery": "Google BigQuery",
             "redshift": "Amazon Redshift"}

OUTCOMES = {
    "pipeline": ("Meetings booked from inbound visitors", "+20% to +30% within two quarters"),
    "service_cost": ("Customer questions resolved by an agent", "30% to 50% of chats and calls"),
    "retention": ("Cross-sell pipeline from existing accounts", "+10% to +15% in year one"),
    "commerce": ("Online conversion rate", "+5% to +10% on assisted sessions"),
}

PHASES = {
    "pilot": [("Phase 0: Discovery", "2 weeks", "Baseline the metrics, map the data, agree the riskiest-assumption test."),
              ("Phase 1: Pilot", "10 weeks", "One agent on one channel with a human in the loop, proving the riskiest assumption."),
              ("Phase 2: Scale", "Next quarter", "More channels and agents once the pilot's exit criteria pass.")],
    "phase1": [("Phase 0: Foundation", "4 weeks", "Data 360 connections, identity rules and trust controls on real data."),
               ("Phase 1: First agents live", "20 weeks", "The first agent on the main channels, measured against the baseline."),
               ("Phase 2: Expand", "Following 6 months", "Second agent, more systems and analytics.")],
    "program": [("Phase 0: Foundation", "6 weeks", "Data 360, identity, MDM and trust controls, with an architecture review board."),
                ("Phase 1: First agents", "4 months", "Highest-value agent and channels, with the riskiest assumption proven first."),
                ("Phase 2: Expand", "4 months", "More agents, systems and business units."),
                ("Phase 3: Optimize", "3 months", "Analytics, model challenger tests and cost tuning.")],
}


def _many(a: dict, key: str) -> set:
    v = a.get(key) or []
    return set(v if isinstance(v, list) else [v])


def pick(a: dict) -> dict[str, int]:
    """Part id -> phase, from the answers given so far (any may be missing)."""
    out = _many(a, "outcome")
    ch = _many(a, "channels")
    sy = _many(a, "systems")
    tr = _many(a, "trust") - {"none"}
    plat, ident, models, timeline = a.get("platform"), a.get("identity"), a.get("models"), a.get("timeline")
    p: dict[str, int] = {}

    def add(i, ph=1):
        p[i] = min(p.get(i, ph), ph)

    # The foundation every design has.
    for i in ("agent_builder", "trust_layer", "data_360", "identity_resolution"):
        add(i)
    add("model_claude")

    # Agents follow outcomes. The first outcome is Phase 1, the second Phase 2.
    agents = {"pipeline": "agentforce_sales", "service_cost": "agentforce_service",
              "retention": "agentforce_marketing", "commerce": "agentforce_commerce"}
    ordered = [o for o in a.get("outcome") or [] if o in agents] if isinstance(a.get("outcome"), list) else []
    for n, o in enumerate(ordered):
        add(agents[o], 1 if n == 0 else 2)
    if "pipeline" in out:
        add("slack", 1)
    if "service_cost" in out:
        add("knowledge", 1 if ordered[:1] == ["service_cost"] else 2)
    if "retention" in out:
        add("tableau_next", 2)

    # Channels.
    if "website" in ch:
        add("web_sdr" if "pipeline" in out else "messaging", 1)
    if "chat" in ch:
        add("messaging", 1 if "service_cost" in out else 2)
    if "phone" in ch:
        add("voice", 2)
    if "email" in ch:
        add("email", 2)
    if "portal" in ch:
        add("portal", 2)

    # Systems.
    if "sf_many" in sy:
        add("crm_multi")
        add("data_cloud_one")
    elif "sf_one" in sy:
        add("crm_single")
    if sy & {"erp", "homegrown", "other_crm"}:
        add("mulesoft", 2)
    if "erp" in sy:
        add("erp", 2)
    if "homegrown" in sy:
        add("heroku", 2)

    # Data.
    if plat in WAREHOUSE:
        add("zero_copy")
        add("warehouse")
    if ident in ("messy", "has_mdm") or ("sf_many" in sy and ident == "some_dupes"):
        add("informatica_mdm")

    # Trust.
    if "barriers" in tr:
        add("info_barrier")
    if tr & {"residency", "pii", "regulated"}:
        add("consent")
    if tr or ordered:
        add("human_loop")
        if "slack" not in p and ("regulated" in tr or "barriers" in tr):
            add("slack", 2)
    add("testing", 1)

    # Models and pace.
    if models in ("claude_gpt", "byom"):
        add("model_open", 3 if timeline == "program" else 2)
    if timeline == "program" and "tableau_next" not in p:
        add("tableau_next", 3)
    if timeline == "pilot":  # a pilot proves one thing: push everything optional to Phase 2
        keep = {"agent_builder", "trust_layer", "data_360", "identity_resolution", "model_claude",
                "testing", "human_loop", "info_barrier", "consent", "informatica_mdm"}
        first_agent = agents.get(ordered[0]) if ordered else None
        first_channel = next((c for c in ("web_sdr", "messaging") if p.get(c) == 1), None)
        for k in list(p):
            if p[k] == 1 and k not in keep and k not in (first_agent, first_channel):
                p[k] = 2
    return p


def riskiest(a: dict) -> dict:
    sy, tr = _many(a, "systems"), _many(a, "trust")
    ident, plat = a.get("identity"), a.get("platform")
    if "sf_many" in sy and ("barriers" in tr or ident in ("some_dupes", "messy")):
        return {"key": "cross_org_identity",
                "text": "We can recognize the same buyer across orgs without leaking one unit's data to another.",
                "why": "Agents personalize with confidence. A false match shows one customer another's context.",
                "test": "Run identity resolution on a real sample from two orgs, then 50 adversarial leak prompts.",
                "pass_criterion": "Match precision of at least 98% and 0 leaks."}
    if ident == "messy":
        return {"key": "identity",
                "text": "Identity resolution is good enough for agents to act on a unified profile.",
                "why": "Duplicates without a master mean the agent may talk to the right person with the wrong history.",
                "test": "Resolve a 10,000-record sample and hand-check 200 merges.",
                "pass_criterion": "At least 97% of reviewed merges correct."}
    if plat == "none" or not plat:
        return {"key": "data_ready",
                "text": "The data the agents need exists, is reachable and is fresh enough.",
                "why": "Without a central platform, grounding depends on point connections that may be stale.",
                "test": "Trace the 10 fields the first agent needs to their source and measure freshness.",
                "pass_criterion": "All 10 reachable through Data 360 and no older than one day."}
    if "phone" in _many(a, "channels"):
        return {"key": "voice",
                "text": "The voice agent answers fast enough to feel natural.",
                "why": "Callers hang up on silence. Grounding plus reasoning must fit inside a conversational pause.",
                "test": "Run 200 scripted calls against the grounded agent.",
                "pass_criterion": "Response under 1.5 seconds for 95% of turns."}
    if "regulated" in tr:
        return {"key": "compliance",
                "text": "Agent answers stay compliant without a person checking every one.",
                "why": "One non-compliant answer can cost more than the program saves.",
                "test": "Red-team the agent with 100 prompts written with compliance.",
                "pass_criterion": "0 non-compliant answers; every refusal routes to a person."}
    return {"key": "value",
            "text": "Customers accept the agent and it resolves enough to matter.",
            "why": "The business case depends on adoption, not just on the technology working.",
            "test": "A/B the agent against today's experience on 10% of traffic for four weeks.",
            "pass_criterion": "Beats the baseline on the main outcome with satisfaction held flat."}


ANALOGY = {
    "cross_org_identity": "Like a hotel group's concierge who greets returning guests by name at any of its hotels, but never tells one guest about another's stay.",
    "identity": "Like a librarian who first merges the duplicate catalog cards, so every reader gets the right book history.",
    "data_ready": "Like a chef checking the pantry before promising the menu: the agent is only as good as the ingredients it can reach.",
    "voice": "Like a great receptionist on the phone: friendly, fast, and quick to hand you to the right person.",
    "compliance": "Like a bank teller with a rulebook built into the counter: helpful, but some drawers simply won't open.",
    "value": "Like opening one new store before a chain: prove customers love it, then scale.",
}


def why(i: str, a: dict) -> str:
    plat = WAREHOUSE.get(a.get("platform") or "", "your platform")
    w = {
        "agent_builder": "One place to define each agent's topics, actions and guardrails, versioned and testable.",
        "trust_layer": "Every prompt is masked, audited and never retained by the model provider.",
        "data_360": "Brings every system's customer data together so agents answer with real context.",
        "identity_resolution": "Turns duplicates across systems into one person and one company.",
        "model_claude": "Default reasoning model, running inside the Salesforce trust boundary.",
        "model_open": "Keeps a challenger model behind the same controls, so no single vendor lock-in.",
        "agentforce_sales": "Works inbound leads around the clock and books meetings for sellers.",
        "agentforce_service": "Resolves routine questions and hands hard ones to people with full context.",
        "agentforce_marketing": "Finds cross-sell moments in unified profiles and personalizes outreach.",
        "agentforce_commerce": "Guides shoppers to the right product and handles orders and returns.",
        "web_sdr": "Your website is your front door; the SDR agent greets and qualifies every visitor.",
        "messaging": "Meets customers in chat on web and mobile with the same agent and rules.",
        "voice": "Phone is still a main channel for you; voice keeps the same agent there.",
        "email": "Follow-ups by email, with a person approving the first ones.",
        "portal": "Signed-in customers let the agent know exactly who it is helping.",
        "slack": "Sellers and experts get hand-offs and approve agent actions where they already work.",
        "tableau_next": "Shows leaders whether the agents move the outcome you picked.",
        "crm_single": "Your org stays the system of record for leads, accounts and opportunities.",
        "crm_multi": "Each business unit keeps its own org; nothing is merged in CRM.",
        "data_cloud_one": "One Data 360 home org shares unified data with all your orgs.",
        "zero_copy": f"Uses {plat} data in place instead of copying it.",
        "warehouse": f"{plat} stays your analytics platform.",
        "informatica_mdm": "Decides who is who before agents act, using golden records and hierarchies.",
        "knowledge": "Agents ground answers in your own docs and policies.",
        "mulesoft": "Turns ERP and homegrown systems into APIs and MCP tools agents can call.",
        "heroku": "Hosts the custom services your homegrown systems need.",
        "erp": "Orders, contracts and renewal dates come from here, read through MuleSoft.",
        "info_barrier": "Business units' data stays separated in data, not just in the prompt.",
        "consent": "Respects consent and keeps regulated data in its region.",
        "human_loop": "People approve risky actions and take over when the agent is unsure.",
        "testing": "Every topic is tested before go-live and traced after.",
    }
    return w.get(i, catalog.components()[i]["does"])


def blueprint(a: dict) -> dict:
    """A complete blueprint from rules only (offline mode, and the live preview)."""
    parts = pick(a)
    cat = catalog.components()
    risk = riskiest(a)
    out = [o for o in (a.get("outcome") or []) if o in OUTCOMES] if isinstance(a.get("outcome"), list) else []
    agents = [cat[i]["name"] for i in parts if cat[i]["layer"] == "agents" and i.startswith("agentforce_")]
    short = {"web_sdr": "your website", "messaging": "web and mobile chat", "voice": "the phone",
             "email": "email", "portal": "your portal"}
    channels = [short[i] for i in parts if i in short and parts[i] == 1]
    lead = agents[0] if agents else "Agentforce"
    on = f" on {channels[0]}" if channels else ""
    extra = []
    if "informatica_mdm" in parts:
        extra.append("Informatica MDM deciding who is who")
    if "info_barrier" in parts:
        extra.append("an information barrier enforced in data")
    tail = (", with " + " and ".join(extra)) if extra else ""
    headline = f"Start with {lead}{on}, grounded in Data 360{tail}."
    trust = [{"control": "Einstein Trust Layer on every prompt and response", "tag": "Fact"}]
    if "info_barrier" in parts:
        trust.append({"control": "Separate data spaces per business unit; only allowlisted fields cross", "tag": "Assumption"})
    if "consent" in parts:
        trust.append({"control": "Consent checks and regional data residency", "tag": "Assumption"})
    if "human_loop" in parts:
        trust.append({"control": "Low-confidence answers and risky actions go to a person", "tag": "Assumption"})
    trust.append({"control": "Test suite and adversarial prompts before each release", "tag": "Assumption"})
    oq = []
    if not a.get("platform") or a.get("platform") == "none":
        oq.append("Which system is the source of truth for each field the agent needs?")
    if "sf_many" in _many(a, "systems"):
        oq.append("Which org should be the Data 360 home org, or should it be a new, neutral one?")
    oq.append("What is today's baseline for the outcome we picked?")
    oq.append("Who owns the agent's answers in the business, and who approves changes?")
    phases = [{"name": n, "duration": d, "scope": s} for n, d, s in PHASES.get(a.get("timeline") or "phase1", PHASES["phase1"])]
    return {
        "headline": headline,
        "analogy": ANALOGY[risk["key"]],
        "summary": ("Your agents sit on one trusted data foundation. Data 360 unifies the customer, the Trust Layer "
                    "guards every prompt, and Claude does the reasoning. Phase 1 proves the riskiest assumption first."),
        "reply": (f"Here's your blueprint: {len(parts)} parts, starting with {lead}. The riskiest assumption is "
                  f"{risk['text'][0].lower() + risk['text'][1:]} Phase 1 is built to test that first."),
        "components": [{"id": i, "why": why(i, a), "tag": cat[i]["tag"] if cat[i]["tag"] == "Fact" else "Assumption",
                        "phase": ph} for i, ph in parts.items()],
        "riskiest_assumption": {k: risk[k] for k in ("text", "why", "test", "pass_criterion")},
        "phases": phases,
        "outcomes": [{"metric": OUTCOMES[o][0], "target": OUTCOMES[o][1] + " (illustrative)", "tag": "Assumption"} for o in out],
        "trust_controls": trust,
        "open_questions": oq,
    }
