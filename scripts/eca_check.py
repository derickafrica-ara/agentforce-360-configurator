"""Prove the External Client App login before Heroku needs it (make eca-check).

Asks for the consumer key and secret (secret hidden), then tries the three calls the
Heroku site makes, in order, and stops at the first failure with the one fix for it:

  1. token     POST {my domain}/services/oauth2/token   (client credentials)
  2. apex      GET  /services/apexrest/blueprint?key=...  (expects 404 = signed in, no such key)
  3. agent     POST api.salesforce.com/einstein/ai-agent/v1/agents/{id}/sessions, then ends it

Nothing is written to disk or printed except pass/fail lines. The key and secret stay in memory.
"""
from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
import uuid

import httpx

ORG = os.environ.get("ORG", "trustgate")
API = os.environ.get("SF_AGENT_API_HOST", "https://api.salesforce.com") + "/einstein/ai-agent/v1"

FIX = {
    "token": ("The org refused the client credentials login. In External Client App Manager > "
              "Blueprint Studio Web: Policies tab > Edit > tick Enable Client Credentials Flow and set "
              "Run As to your admin user, Save. Then wait 2 to 10 minutes (new apps take a while) and retry. "
              "An 'invalid_client' error usually means the key or secret was pasted wrong."),
    "apex": ("Signed in, but Apex REST refused. Give the Run As user the Blueprint_Studio_Agent permission "
             "set (make org-deploy assigns it to you, so pick yourself as Run As) and check the app has the "
             "api scope."),
    "agent": ("Signed in, but the Agent API refused. Check: the app has the chatbot_api and sfap_api scopes "
              "and 'Issue JWT-based access tokens for named users' is ticked; the Blueprint_Studio agent is "
              "Active in Agentforce Builder; then retry after a few minutes. Until then the Heroku site uses "
              "the Apex path (Claude still designs; the agent's routing step is skipped)."),
}


def sf(*args: str) -> dict:
    p = subprocess.run(["sf", *args, "--target-org", ORG, "--json"], capture_output=True, text=True, timeout=90)
    return json.loads(p.stdout or "{}").get("result") or {}


def fail(step: str, detail: str) -> None:
    print(f"✗ {step}: {detail}")
    print(f"  Fix: {FIX[step]}")
    sys.exit(1)


def main() -> None:
    domain = (sf("org", "display").get("instanceUrl") or "").rstrip("/")
    if not domain:
        print(f"✗ sf is not logged in to {ORG}. Run: sf org login web --alias {ORG}")
        sys.exit(1)
    recs = sf("data", "query", "--query",
              "SELECT Id FROM BotDefinition WHERE DeveloperName = 'Blueprint_Studio' LIMIT 1").get("records") or []
    agent_id = recs[0]["Id"] if recs else ""
    print(f"Org {domain}")
    print(f"Agent {agent_id or 'not found: publish it with make org-agent'}")

    cid = input("External Client App consumer key: ").strip()
    secret = getpass.getpass("External Client App consumer secret (input hidden): ").strip()
    if not cid or not secret:
        print("Both are needed.")
        sys.exit(1)

    http = httpx.Client(timeout=60)
    r = http.post(f"{domain}/services/oauth2/token",
                  data={"grant_type": "client_credentials", "client_id": cid, "client_secret": secret})
    secret = ""
    if r.status_code != 200:
        fail("token", f"HTTP {r.status_code} {r.text[:160]}")
    token = r.json().get("access_token", "")
    print("✓ token: the org accepts the app's client credentials login")
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}

    r = http.get(f"{domain}/services/apexrest/blueprint", headers=h, params={"key": "eca-check-00000000"})
    if r.status_code not in (200, 404):
        fail("apex", f"HTTP {r.status_code} {r.text[:160]}")
    print("✓ apex: Apex REST answers with this login (the Heroku backup path works)")

    if not agent_id:
        fail("agent", "no Blueprint_Studio agent in the org")
    r = http.post(f"{API}/agents/{agent_id}/sessions", headers=h, json={
        "externalSessionKey": str(uuid.uuid4()), "instanceConfig": {"endpoint": domain},
        "streamingCapabilities": {"chunkTypes": ["Text"]}, "bypassUser": True})
    if r.status_code not in (200, 201):
        fail("agent", f"HTTP {r.status_code} {r.text[:160]}")
    sid = r.json().get("sessionId", "")
    http.delete(f"{API}/sessions/{sid}", headers={**h, "x-session-end-reason": "UserRequest"})
    print("✓ agent: the Agent API opened and closed a Blueprint Studio session")
    print("All three pass. Run: make heroku   (it asks for the same key and secret once more)")


if __name__ == "__main__":
    main()
