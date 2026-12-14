# Setup: Jack's org, then Heroku

Blueprint Studio runs in the same Developer Edition org as Jack (`trustgate`) and uses Jack's
`Anthropic_API` Named Credential and agent user. No API key goes into this repo, Heroku or chat.

## 1. Deploy to the org (about 5 minutes, on the Mac)

```bash
cd ~/agentforce-360-configurator   # git clone https://github.com/derickafrica-ara/agentforce-360-configurator
make org-deploy        # object, Apex, static resource, permission set (assigned to you)
make org-test          # Apex tests
make org-check         # one live Claude design from Apex: expect "BLUEPRINT CHECK mode=CLAUDE"
make org-agent-user    # Jack's agent user gets Blueprint_Studio_Agent; writes it into the .agent file (don't commit that)
make org-agent         # validate and publish the Blueprint_Studio agent
```

Then, in **Agentforce Builder**, open *Jack, Blueprint Studio* and **activate** the newest version.

Try it on the laptop with the real agent: `make run` and open http://localhost:8020. In the
header, the mode pill should read **Agentforce · CLI**.

## 2. External Client App, so Heroku can call the org (about 5 minutes, in Setup)

The laptop uses your `sf` login. Heroku needs its own app login (client credentials flow).

1. **Setup > External Client App Manager > New External Client App.**
   Name `Blueprint Studio Web`, contact email yours, distribution *Local*.
2. **Enable OAuth.** Callback URL `https://login.salesforce.com/services/oauth2/success`.
   Scopes: *Manage user data via APIs (api)*, *Perform requests at any time (refresh_token, offline_access)*,
   *Access chatbot services (chatbot_api)*, *Access the Salesforce API Platform (sfap_api)*.
   Tick **Enable Client Credentials Flow** and **Issue JSON Web Token (JWT)-based access tokens for named users**.
   Create it.
3. **Policies tab > Edit.** Under OAuth Flows, tick **Enable Client Credentials Flow** and set
   **Run As** to your admin user, which has the Blueprint_Studio_Agent permission set. Save.
4. **Settings tab > OAuth Settings > Consumer Key and Secret.** Keep the page open; step 3 below asks for them.
5. Agent API access *(Assumption, to verify in this org)*: if the agent's page in Builder has a
   **Connections** tab, add an **API** connection that uses `Blueprint Studio Web`. If the Agent API
   still refuses, the site uses the Apex path automatically. Claude still designs, but the agent's
   routing step is skipped, and the run strip shows that honestly.

## 3. Heroku (about 5 minutes, on the Mac)

```bash
brew install heroku/brew/heroku && heroku login     # once
make heroku APP=blueprint-studio-jack               # asks for the consumer key and secret (secret hidden)
curl -s https://<app-url>/api/status                # "org": true means the Agent API path is configured
```

Daily operation:

| Need | Command |
|---|---|
| Redeploy after a merge | `git pull && make heroku-deploy` |
| Stop live AI right now | `make heroku-off`, which switches to the crew's rules only (`make heroku-on` to undo) |
| Watch traffic | `make heroku-logs` |
| Change the limits | `heroku config:set STUDIO_DAILY_AI_CAP=50 STUDIO_PER_IP_HOUR=3 -a blueprint-studio-jack` |

## Paths, best first

| Mode | Route | Where |
|---|---|---|
| org | Agent API, Agentforce agent, Apex action, Named Credential, Claude | Heroku |
| cli | `sf agent preview`, the same agent | laptop |
| apex | Apex REST, the same Apex service (skips the agent's routing step) | either |
| direct | the server calls Claude itself (`ANTHROPIC_API_KEY` or `ant auth login`) | laptop backup |
| offline | the crew's rules, no network | always works |
