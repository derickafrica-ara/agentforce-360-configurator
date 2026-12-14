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

## 2. External Client App, so Heroku can call the org (about 10 minutes, in Setup)

The laptop uses your `sf` login. Heroku needs its own app login (the client credentials flow).
Steps follow Salesforce's [Agent API Get Started](https://developer.salesforce.com/docs/ai/agentforce/guide/agent-api-get-started.html) (Fact, checked 2026-12-14).
Think of it as a staff badge for the website: Salesforce issues it once, and the site shows it on every call.

1. **Setup > Quick Find "External Client App" > External Client App Manager > New External Client App.**
   Name `Blueprint Studio Web`, contact email yours, distribution *Local*.
2. **API (Enable OAuth Settings): tick Enable OAuth.** Callback URL `https://login.salesforce.com/services/oauth2/success`.
   Add these scopes:
   - *Manage user data via APIs (api)*
   - *Perform requests at any time (refresh_token, offline_access)*
   - *Access chatbot services (chatbot_api)*
   - *Access the Salesforce API Platform (sfap_api)*
3. **Flow Enablement:** tick **Enable Client Credentials Flow** and
   **Issue JSON Web Token (JWT)-based access tokens for named users**.
4. **Security:** untick **Require secret for Web Server Flow**, **Require secret for Refresh Token Flow** and
   **Require Proof Key for Code Exchange (PKCE)**. Click **Create**.
5. **Policies tab > Edit.** Under *OAuth Flows and External Client App Enhancements*, tick
   **Enable Client Credentials Flow** and set **Run As (Username)** to your admin username. That user has the
   Blueprint_Studio_Agent permission set (`make org-deploy` assigned it), which Apex REST needs. **Save.**
6. **Settings tab > OAuth Settings > Consumer Key and Secret.** Salesforce may email you a code first.
   Keep this page open for the next step. Never paste the secret into a file or a chat.
7. **Prove it on the Mac:** `make eca-check`. It asks for the key and secret (secret hidden) and tries the
   three calls Heroku makes: the token, Apex REST and an Agent API session. Each failure prints its one fix.
   A brand-new app can take 2 to 10 minutes before the token works, so retry once before changing anything.

## Fallbacks, if the app login won't work

The site always picks the best path that answers, so a failed login never breaks the page.

| What `make eca-check` says | What the Heroku site does | What to do |
|---|---|---|
| All three pass | Agentforce agent, then Claude (mode button **Agentforce · live**) | Nothing. Run `make heroku`. |
| Token and Apex pass, agent fails | Apex service, then Claude (mode button **Apex · Claude**); the agent's routing step is skipped and the run strip says so | Deploy anyway. Fix the agent later; the fix line names the likely cause. |
| Token fails | The crew's rules only (mode button **Offline rules**): the interview and diagram still work, without Claude | Deploy anyway so the takeaway URL is live, then fix the app and run `make heroku` again. |
| No Heroku at all | Not applicable | The panel close runs on the laptop (`make run`, `localhost:8020`, the CLI path). Point the takeaway at the GitHub repo instead of a URL. |

## 3. Heroku (about 5 minutes, on the Mac)

```bash
brew install heroku/brew/heroku && heroku login     # once
make eca-check                                      # prove the app login first (section 2, step 7)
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
