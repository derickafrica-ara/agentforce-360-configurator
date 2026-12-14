#!/usr/bin/env bash
# Create (or reuse) the Heroku app, set its config vars, and deploy this branch.
#
#   heroku login                         # once
#   make heroku APP=blueprint-studio-jack [ORG=trustgate]
#
# Asks for the External Client App's consumer key and secret (secret with hidden input).
# They go straight to Heroku config vars: never into a file, a log or this repo.
# SKIP_SECRETS=1 make heroku   keeps the key and secret already set.
set -euo pipefail
APP="${APP:-blueprint-studio-jack}"
ORG="${ORG:-trustgate}"

command -v heroku >/dev/null || { echo "Heroku CLI not found: brew install heroku/brew/heroku"; exit 1; }
heroku auth:whoami >/dev/null 2>&1 || { echo "Run heroku login first."; exit 1; }

if heroku apps:info -a "$APP" >/dev/null 2>&1; then
  echo "Using Heroku app $APP"
else
  heroku create "$APP" --stack heroku-24
fi
heroku git:remote -a "$APP" -r heroku >/dev/null

DOMAIN="$(sf org display --target-org "$ORG" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["instanceUrl"])')"
AGENT_ID="$(sf data query --target-org "$ORG" --json --query "SELECT Id FROM BotDefinition WHERE DeveloperName = 'Blueprint_Studio' LIMIT 1" \
  | python3 -c 'import json,sys; r=json.load(sys.stdin)["result"]["records"]; print(r[0]["Id"] if r else "")')"
echo "Org: $DOMAIN"
echo "Agent: ${AGENT_ID:-not found (the site uses the Apex path until the agent is published)}"

if [ "${SKIP_SECRETS:-0}" != "1" ]; then
  printf 'External Client App consumer key: '
  IFS= read -r CID
  printf 'External Client App consumer secret (input hidden): '
  IFS= read -rs CSECRET
  echo
  if [ -z "$CID" ] || [ -z "$CSECRET" ]; then echo "Both are needed."; exit 1; fi
  heroku config:set -a "$APP" SF_CLIENT_ID="$CID" SF_CLIENT_SECRET="$CSECRET" >/dev/null
  CSECRET=""
  echo "✓ consumer key and secret stored as Heroku config vars"
fi
heroku config:set -a "$APP" SF_MY_DOMAIN="$DOMAIN" SF_AGENT_ID="$AGENT_ID" STUDIO_MODE=org STUDIO_CLI=0 \
  STUDIO_DAILY_AI_CAP="${STUDIO_DAILY_AI_CAP:-150}" STUDIO_PER_IP_HOUR="${STUDIO_PER_IP_HOUR:-6}" >/dev/null
echo "✓ config set"

git push heroku HEAD:main
URL="$(heroku apps:info -a "$APP" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["app"]["web_url"])')"
echo "Live: $URL"
echo "Check: curl -s ${URL%/}/api/status"
