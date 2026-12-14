#!/usr/bin/env bash
# Prepare the agent user Blueprint Studio runs as (the same user as Jack), then write its username into the .agent file (locally).
#   make org-agent-user [AGENT_USER=name@example.com] [ORG=trustgate]
# Gives the user two permission sets:
#   * Blueprint Studio Agent: run the design action, save blueprints and use the Anthropic key principal.
#   * Agentforce Service Agent User: without it, Commit Version, Preview and the Agent API fail
#     with "Something went wrong" (seen in the Developer Edition org on 2026-12-12).
set -euo pipefail
ORG="${ORG:-trustgate}"
AGENT_FILE="force-app/main/default/aiAuthoringBundles/Blueprint_Studio/Blueprint_Studio.agent"

q() { sf data query --target-org "$ORG" --json --query "$1"; }
field() { python3 -c "import json,sys; r=json.load(sys.stdin)['result']['records']; print(r[0]['$1'] if r else '')"; }

USER_NAME="${AGENT_USER:-}"
if [ -z "$USER_NAME" ]; then
  USER_NAME="$(q "SELECT Username FROM User WHERE Profile.Name = 'Einstein Agent User' AND IsActive = true ORDER BY CreatedDate DESC LIMIT 1" | field Username)"
fi
if [ -z "$USER_NAME" ]; then
  echo "No active Einstein Agent user found. Create one in Setup > Users (profile Einstein Agent User), or pass AGENT_USER=..." >&2
  exit 1
fi
echo "Agent user: $USER_NAME"

# Look the Agentforce permission set up by its label, so we don't depend on its API name.
SVC_PS="$(q "SELECT Name FROM PermissionSet WHERE Label = 'Agentforce Service Agent User' LIMIT 1" | field Name)"
if [ -z "$SVC_PS" ]; then
  echo "Permission set 'Agentforce Service Agent User' not found. Is Agentforce enabled in Setup?" >&2
  exit 1
fi

# Already assigned counts as done: the trust-gate fix may have assigned the Agentforce set to this user.
for ps in Blueprint_Studio_Agent "$SVC_PS"; do
  have="$(q "SELECT Id FROM PermissionSetAssignment WHERE Assignee.Username = '$USER_NAME' AND PermissionSet.Name = '$ps' LIMIT 1" | field Id)"
  if [ -n "$have" ]; then echo "  $ps: already assigned"; continue; fi
  if out="$(sf org assign permset --name "$ps" --target-org "$ORG" --on-behalf-of "$USER_NAME" 2>&1)"; then
    echo "  $ps: assigned"
  elif echo "$out" | grep -qiE "duplicate|already"; then
    echo "  $ps: already assigned"
  else
    echo "$out" >&2; exit 1
  fi
done

if grep -q UPDATE_WITH_YOUR_DEFAULT_AGENT_USER "$AGENT_FILE"; then
  sed -i.bak "s/UPDATE_WITH_YOUR_DEFAULT_AGENT_USER/$USER_NAME/" "$AGENT_FILE" && rm -f "$AGENT_FILE.bak"
  echo "  default_agent_user set in $AGENT_FILE (local change; don't commit it)"
fi
