.PHONY: venv run-api run-harness docker-build up down load sim k8s-up dash smoke

venv:
	python -m venv .venv
	. .venv/bin/activate && pip install -r requirements.txt

run-api:
	uvicorn coding_loop_base.app.main:app --reload --port 9001

run-harness:
	python failure_injection_harness/run_harness.py --base-url http://localhost:9001

# ---- Production-readiness targets -------------------------------------------

# Build the production container image.
docker-build:
	docker build -t investment-decision-engine:local .

# Bring the full local stack up (api + Prometheus + Grafana).
up:
	docker compose up --build -d

# Tear down the local stack.
down:
	docker compose down -v

# Locust SLO gate against a running API on :9001.
# Override host/users/duration: make load HOST=http://localhost:9001 USERS=200 DURATION=6m
HOST ?= http://localhost:9001
USERS ?= 50
SPAWN ?= 4
DURATION ?= 2m
load:
	locust -f loadtest/locustfile.py --headless \
		-u $(USERS) -r $(SPAWN) -t $(DURATION) \
		--host $(HOST) --html loadtest/report.html --csv loadtest/stress

# Poisson + diurnal traffic simulator (jsonl on stdout).
sim:
	python loadtest/traffic_simulator.py --host $(HOST) \
		--base-qps 20 --peak-qps 100 --cycle 300 --duration 600

# Apply k8s manifests to the current kubectl context.
k8s-up:
	kubectl apply -f deploy/k8s/deployment.yaml

# Open the Grafana dashboard URL (assumes `make up` is running).
dash:
	@echo "Grafana: http://localhost:3000 (admin/admin)"
	@echo "Prometheus: http://localhost:9090"
	@which open >/dev/null 2>&1 && open http://localhost:3000 || true

# One-shot end-to-end smoke test against a running API.
smoke:
	@echo "==> GET /health"
	@curl -fsS $(HOST)/health && echo
	@echo "==> POST /seed/budget"
	@curl -fsS -X POST $(HOST)/seed/budget \
		-H 'content-type: application/json' \
		-d '{"subject_id":"smoke","budget":1000000}' && echo
	@echo "==> POST /decide"
	@curl -fsS -X POST $(HOST)/decide \
		-H 'content-type: application/json' \
		-H 'Idempotency-Key: smoke-1' \
		-d '{"request_id":"smoke-1","subject_id":"smoke","context":{"signal":"rebalance"}}' && echo
	@echo "==> GET /admin/decision_events"
	@curl -fsS $(HOST)/admin/decision_events && echo
	@echo "smoke OK"
