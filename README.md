# Agentforce 360 Blueprint Studio

**Jack's crew interviews you, and an Agentforce agent has Claude design your Agentforce 360 architecture.**

This is the next step after [Jack for Architecture](https://github.com/derickafrica-ara/jack-architecture-advisor). Jack works like a GPS: you already have a route (the S&P Global design), you change one constraint, and Jack redraws the route. Blueprint Studio works like a kitchen designer. It asks how you cook and who lives in the house, then lays out a floor plan from a standard set of cabinets, which here are the Agentforce 360 parts.

> A demo built for a Salesforce Data & AI Technical Architect panel, using public facts and synthetic data. A suggested architecture is a starting point for discovery, not a quote or official Salesforce guidance. The characters are original.

![Blueprint Studio](docs/img/designed.jpg)

## What it does

1. **Interview.** Nine standard questions, each asked by the crew member who owns that area: Jack covers outcomes, industry and pace, Link covers channels and systems, Dot covers the data platform and identity, Warden covers trust rules, and Orbit covers models.
2. **Live sketch.** After every answer, the blueprint redraws from the crew's rules (`configurator/rules.py`). This step uses no AI and is instant.
3. **Design.** The answers go to the **Blueprint_Studio** Agentforce agent. Its topic runs the **Design with Claude** Apex action, which calls Claude through Jack's `Anthropic_API` Named Credential with a strict JSON schema, then saves the result on an `Architecture_Blueprint__c` record.
4. **Change anything.** For example, "we can't use Snowflake", "make Phase 1 smaller" or "explain this to my CFO". The same agent and action change the saved blueprint.
5. **Take it away.** Download a PDF or copy a share link.

Each blueprint includes parts by layer, each with a reason, a phase (1, 2 or 3) and a tag (Fact, Assumption or Synthetic). It also lists the riskiest assumption with a test and a pass bar, a phased plan, illustrative outcomes, trust controls, open questions, and public sources for every Fact.

## How it's built

```
Browser ──► Heroku (FastAPI) ──Agent API──► Agentforce agent "Blueprint_Studio" (Claude Sonnet 5.5 on Bedrock: routing)
                 │                               └─ topic Blueprint Designer ─► Apex action Design with Claude
                 │                                      └─ Named Credential Anthropic_API ─► Claude (Opus 5.5, JSON schema)
                 │                                      └─ saves Architecture_Blueprint__c (key, answers, blueprint, version)
                 └──Apex REST GET /blueprint?key=…──► reads the saved blueprint back, then checks it against the catalog
```

| Guardrail | Where |
|---|---|
| Claude can only pick parts that are in the catalog (the schema's `enum`), and the server drops anything else | `catalog/components.yaml`, `configurator/blueprint.py` |
| Claude can't upgrade a catalog Assumption to a Fact. Outcome targets are always Assumptions | `configurator/blueprint.py` |
| Visitor text is one line, at most 400 characters, and marked as data in the prompt | `configurator/design.py`, `BlueprintService.clip` |
| The browser never talks to Salesforce or Claude, and holds no secrets | `server/app.py` |
| Live AI limits: per visitor per hour, per day, and per blueprint, plus a kill switch | `configurator/guard.py`, `make heroku-off` |
| The site never depends on the agent copying JSON. It reads the record back by key | `server/app.py agent_turn` |
| Every path falls back to the next one: org, then cli, apex, direct and offline | `server/app.py run` |

## Run it

```bash
make run-offline          # no network: the crew's rules only, http://localhost:8020
make run                  # MODE=cli: the real agent through your sf login (laptop)
make test                 # 18 Python tests; Apex tests: make org-test
```

Deploying to Jack's org and to Heroku is covered in [docs/SETUP.md](docs/SETUP.md).

## Repository map

| Path | What it is |
|---|---|
| `catalog/` | Parts catalog (with sources and tags), the interview, the system prompt. **Source of truth.** |
| `configurator/` | Rules, prompt builder, blueprint checks, Salesforce clients, rate limits |
| `server/app.py` | The FastAPI backend and the path chain |
| `web/index.html` | The whole page: hero, interview, live blueprint and results |
| `force-app/` | Object, Apex (service, action, REST, tests), static resource, permission set, agent |
| `scripts/` | Static resource builder, agent user setup, Heroku setup, live check |
