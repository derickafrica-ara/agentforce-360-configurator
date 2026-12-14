"""Salesforce clients. Secrets come from the environment only (see .env.example).

    AgentApi  - Agent API with an External Client App (client credentials): the Heroku path
    AgentCli  - `sf agent preview` with the Salesforce CLI login: the laptop path
    ApexRest  - Apex REST with either login: backup path, and reading saved blueprints

Adapted from github.com/derickafrica-ara/jack-architecture-advisor (jack/agent_api.py).
"""
from __future__ import annotations

import os
import time
import uuid

import httpx

API = os.environ.get("SF_AGENT_API_HOST", "https://api.salesforce.com") + "/einstein/ai-agent/v1"


def looks_like_session_id(token: str) -> bool:
    """A Salesforce session id is '<15-18 char org id>!<long secret>'. A masked token isn't."""
    org, _, rest = token.partition("!")
    return len(org) in (15, 18) and len(rest) >= 60


class SalesforceAuth:
    """Client credentials token for the External Client App. Shared by both org paths."""

    def __init__(self):
        self.domain = os.environ["SF_MY_DOMAIN"].rstrip("/")  # https://<mydomain>.my.salesforce.com
        self.client_id = os.environ["SF_CLIENT_ID"]
        self.client_secret = os.environ["SF_CLIENT_SECRET"]
        self._token, self._token_at = None, 0.0
        self.http = httpx.Client(timeout=130)

    @staticmethod
    def configured() -> bool:
        return all(os.environ.get(k) for k in ("SF_MY_DOMAIN", "SF_CLIENT_ID", "SF_CLIENT_SECRET"))

    def token(self) -> str:
        if not self._token or time.time() - self._token_at > 1500:
            r = self.http.post(f"{self.domain}/services/oauth2/token", data={
                "grant_type": "client_credentials",
                "client_id": self.client_id, "client_secret": self.client_secret})
            r.raise_for_status()
            self._token, self._token_at = r.json()["access_token"], time.time()
        return self._token

    def _h(self):
        return {"Authorization": f"Bearer {self.token()}", "Content-Type": "application/json",
                "Accept": "application/json"}


class AgentApi(SalesforceAuth):
    """Primary path: a real Agentforce session for the Blueprint Studio agent."""

    def __init__(self):
        super().__init__()
        self.agent_id = os.environ["SF_AGENT_ID"]  # 0Xx... of Blueprint_Studio

    @staticmethod
    def configured() -> bool:
        return SalesforceAuth.configured() and bool(os.environ.get("SF_AGENT_ID"))

    def start(self) -> dict:
        r = self.http.post(f"{API}/agents/{self.agent_id}/sessions", headers=self._h(), json={
            "externalSessionKey": str(uuid.uuid4()),
            "instanceConfig": {"endpoint": self.domain},
            "streamingCapabilities": {"chunkTypes": ["Text"]},
            "bypassUser": True,
        })
        r.raise_for_status()
        body = r.json()
        greeting = " ".join(m.get("message", "") for m in body.get("messages", []) if m.get("message"))
        return {"session_id": body["sessionId"], "greeting": greeting}

    def send(self, session_id: str, seq: int, text: str) -> str:
        r = self.http.post(f"{API}/sessions/{session_id}/messages", headers=self._h(), json={
            "message": {"sequenceId": seq, "type": "Text", "text": text}})
        r.raise_for_status()
        return "\n\n".join(m["message"] for m in r.json().get("messages", []) if m.get("message"))

    def end(self, session_id: str) -> None:
        self.http.delete(f"{API}/sessions/{session_id}",
                         headers={**self._h(), "x-session-end-reason": "UserRequest"})


class ApexRest(SalesforceAuth):
    """Apex REST with either the External Client App token or, on a laptop, the sf CLI login."""

    def __init__(self):
        if SalesforceAuth.configured():
            super().__init__()
            self._cli_org = None
        else:
            self._cli_org = os.environ["STUDIO_SF_ORG"]
            self._token, self._token_at, self.domain = None, 0.0, ""
            self.http = httpx.Client(timeout=130)

    @staticmethod
    def configured() -> bool:
        return SalesforceAuth.configured() or AgentCli.configured()

    def token(self) -> str:
        if self._cli_org is None:
            return super().token()
        if not self._token or time.time() - self._token_at > 900:
            import json
            import subprocess
            def sf(*args):
                p = subprocess.run(["sf", *args, "--target-org", self._cli_org, "--json"],
                                   capture_output=True, text=True, timeout=60)
                return json.loads(p.stdout or "{}").get("result") or {}
            # sf org display masks accessToken on newer CLIs; show-access-token returns the real one.
            token = sf("org", "auth", "show-access-token").get("accessToken") or ""
            if not looks_like_session_id(token):
                raise RuntimeError("no usable session from sf org auth show-access-token; run sf org login web")
            self._token, self._token_at = token, time.time()
            self.domain = (sf("org", "display").get("instanceUrl") or "").rstrip("/")
        return self._token

    """Apex REST: runs the same Apex service as the agent's action (backup path), and reads a
    saved blueprint back by key (used after every agent turn, so the page never has to parse
    the agent's chat text)."""

    def design(self, request: str) -> dict:
        headers = self._h()  # resolves the token (and, for the CLI login, the instance URL) first
        r = self.http.post(f"{self.domain}/services/apexrest/blueprint", headers=headers, json={"request": request})
        r.raise_for_status()
        return r.json()

    def fetch(self, key: str) -> dict:
        headers = self._h()
        r = self.http.get(f"{self.domain}/services/apexrest/blueprint", headers=headers, params={"key": key})
        if r.status_code == 404:
            return {}
        r.raise_for_status()
        return r.json()


class AgentCli:
    """The real published agent through the Salesforce CLI (`sf agent preview`), using the
    CLI's own login. No External Client App needed; good for a laptop demo. Needs `sf` on PATH
    and STUDIO_SF_ORG (an org alias the CLI is logged in to)."""

    API_NAME = os.environ.get("STUDIO_AGENT_API_NAME", "Blueprint_Studio")

    def __init__(self):
        self.org = os.environ["STUDIO_SF_ORG"]

    @staticmethod
    def configured() -> bool:
        import shutil
        return bool(os.environ.get("STUDIO_SF_ORG")) and shutil.which("sf") is not None

    def _sf(self, *args: str, timeout: int = 150) -> dict:
        import json
        import subprocess
        p = subprocess.run(["sf", "agent", "preview", *args, "--target-org", self.org,
                            "--api-name", self.API_NAME, "--json"],
                           capture_output=True, text=True, timeout=timeout)
        try:
            out = json.loads(p.stdout or "{}")
        except ValueError:
            out = {}
        if p.returncode != 0 or out.get("status", 1) != 0:
            raise RuntimeError(out.get("message") or (p.stderr or p.stdout)[-300:] or "sf agent preview failed")
        return out["result"]

    def start(self) -> dict:
        return {"session_id": self._sf("start", timeout=60)["sessionId"], "greeting": ""}

    def send(self, session_id: str, text: str) -> str:
        r = self._sf("send", "--session-id", session_id, "--utterance", text)
        return "\n\n".join(m["message"] for m in r.get("messages", []) if m.get("message"))

    def end(self, session_id: str) -> None:
        self._sf("end", "--session-id", session_id, timeout=30)
