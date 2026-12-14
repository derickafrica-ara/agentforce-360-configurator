.PHONY: setup run run-offline test check resource org-deploy org-agent-user org-agent org-check org-test eca-check heroku heroku-deploy heroku-off heroku-on heroku-logs

PY ?= python3
ORG ?= trustgate
APP ?= blueprint-studio-jack
VENV := .venv
BIN := $(VENV)/bin
MODE ?= cli
PORT ?= 8020

setup:            ## virtualenv + dependencies
	@test -x $(BIN)/python || $(PY) -m venv $(VENV)
	@$(BIN)/pip install -q -r requirements-dev.txt

run: setup        ## the site at http://localhost:8020 (MODE=org|cli|apex|direct|offline)
	STUDIO_MODE=$(MODE) STUDIO_SF_ORG=$${STUDIO_SF_ORG-$(ORG)} $(BIN)/uvicorn server.app:app --port $(PORT)

run-offline: setup  ## the site with no network at all (the crew's rules)
	STUDIO_MODE=offline $(BIN)/uvicorn server.app:app --port $(PORT)

resource: setup   ## regenerate the BlueprintStudio static resource from catalog/*
	$(BIN)/python scripts/build_resource.py

test: setup       ## rules, catalog, prompt shape, server fallbacks
	$(BIN)/pytest -q

check: test       ## everything CI runs (Python side)
	$(BIN)/python scripts/build_resource.py --check
	$(BIN)/python scripts/check_apex_reserved.py
	bash -n scripts/org_agent_user.sh scripts/heroku_setup.sh
	$(BIN)/python -m py_compile scripts/eca_check.py

org-deploy:       ## deploy the object, Apex, static resource and permission set to $(ORG)
	sf project deploy start --target-org $(ORG) --wait 20 \
	  --source-dir force-app/main/default/objects \
	  --source-dir force-app/main/default/staticresources \
	  --source-dir force-app/main/default/classes \
	  --source-dir force-app/main/default/permissionsets
	@sf org assign permset --name Blueprint_Studio_Agent --target-org $(ORG) >/dev/null 2>&1 \
	  && echo "Blueprint_Studio_Agent assigned to you" || echo "Blueprint_Studio_Agent already assigned to you"

org-agent-user:   ## give Jack's agent user this permission set and set default_agent_user (AGENT_USER=... optional)
	ORG=$(ORG) AGENT_USER=$(AGENT_USER) bash scripts/org_agent_user.sh

org-agent:        ## deploy, then validate and publish the Blueprint_Studio agent (activate it in Builder)
	@grep -q UPDATE_WITH_YOUR_DEFAULT_AGENT_USER force-app/main/default/aiAuthoringBundles/Blueprint_Studio/Blueprint_Studio.agent && \
	  echo "Run make org-agent-user first." && exit 1 || true
	$(MAKE) --no-print-directory org-deploy
	sf agent validate authoring-bundle --api-name Blueprint_Studio --target-org $(ORG)
	sf agent publish authoring-bundle --api-name Blueprint_Studio --target-org $(ORG)
	@echo "Published. In Agentforce Builder, activate the newest Blueprint Studio version."

org-check:        ## one live Claude design from Apex through Jack's Named Credential
	sf apex run --target-org $(ORG) --file scripts/org/check_design.apex | grep -E "BLUEPRINT CHECK|Error|error" || true

org-test:         ## Apex tests in the org
	sf apex run test --target-org $(ORG) --class-names BlueprintServiceTest --result-format human --code-coverage --wait 10

eca-check: setup  ## prove the External Client App login (token, Apex REST, Agent API) before Heroku
	ORG=$(ORG) $(BIN)/python scripts/eca_check.py

heroku:           ## create or reuse the Heroku app, set config vars (asks for the ECA key and secret), deploy
	APP=$(APP) ORG=$(ORG) bash scripts/heroku_setup.sh

heroku-deploy:    ## deploy this branch to Heroku again
	git push heroku HEAD:main

heroku-off:       ## kill switch: the public site uses the crew's rules only
	heroku config:set -a $(APP) STUDIO_AI_OFF=1

heroku-on:        ## live AI back on
	heroku config:unset -a $(APP) STUDIO_AI_OFF

heroku-logs:      ## follow the Heroku logs
	heroku logs --tail -a $(APP)
