# Guess the Footballer — common tasks.  Run `make` or `make help` for the list.
# Every target is a thin wrapper around a docker compose / npm command, so the same commands
# can be run by hand where `make` is unavailable (e.g. plain Windows): see docs/ENVIRONMENT_SETUP.md.

COMPOSE      ?= docker compose
PROD_ENV     ?= .env.production
PROD_COMPOSE ?= docker compose -f docker-compose.prod.yml --env-file $(PROD_ENV)
SERVICE      ?=
# Hosted database for the cloud-* targets (free hosting: Neon). Pass it on the command line or
# export it; it is never written to a file. The recipes are not echoed, so it stays off screen.
CLOUD_DATABASE_URL ?=
CLOUD_RUN    = DATABASE_URL='$(CLOUD_DATABASE_URL)' $(COMPOSE) run --rm -e DATABASE_URL backend
ARGS         ?=
STAMP        := $(shell date +%Y%m%d-%H%M%S)

.DEFAULT_GOAL := help
.PHONY: help up down restart logs ps shell psql migrate migration \
        test test-backend test-frontend lint typecheck check seo-check \
        ingest ingest-incremental features data-report data-status snapshot-export snapshot-import \
        db-backup prod-config prod-build prod-up prod-down prod-ps prod-logs prod-migrate \
        prod-ingest prod-backup prod-restore cloud-migrate cloud-import

help: ## Show this help
	@awk 'BEGIN {FS = ":.*## "} /^## / {printf "\n\033[1m%s\033[0m\n", substr($$0, 4)} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## Development stack
up: ## Build and start everything (http://localhost:3000, API :8000, Mailpit :8025)
	$(COMPOSE) up -d --build

down: ## Stop the stack (data volumes are kept)
	$(COMPOSE) down

restart: ## Restart one service: make restart SERVICE=frontend
	$(COMPOSE) restart $(SERVICE)

logs: ## Follow logs, optionally of one service: make logs SERVICE=backend
	$(COMPOSE) logs -f $(SERVICE)

ps: ## Show service status
	$(COMPOSE) ps

shell: ## Shell in the backend container
	$(COMPOSE) exec backend bash

psql: ## psql in the development database
	$(COMPOSE) exec postgres sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

migrate: ## Apply database migrations
	$(COMPOSE) exec backend alembic upgrade head

migration: ## Create a migration from model changes: make migration MSG="add widget table"
	@test -n "$(MSG)" || (echo 'Usage: make migration MSG="describe the change"' && exit 1)
	$(COMPOSE) exec backend alembic revision --autogenerate -m "$(MSG)"

## Quality
test: test-backend test-frontend ## Run all automated tests

test-backend: ## Backend tests (pytest, uses the gtf_test database)
	$(COMPOSE) exec -T backend pytest -q

test-frontend: ## Frontend unit tests (Vitest)
	cd frontend && npm test

lint: ## Ruff (backend) + ESLint (frontend)
	$(COMPOSE) exec -T backend ruff check app ingestion tests migrations
	cd frontend && npm run lint

typecheck: ## TypeScript type check
	cd frontend && npm run typecheck

check: lint typecheck test ## Everything CI should run

seo-check: ## SEO acceptance checks against a running production build: make seo-check BASE=https://www.example.com
	@test -n "$(BASE)" || (echo 'Usage: make seo-check BASE=<url of a running production build> [SITE=<canonical origin>]' && exit 1)
	cd frontend && node scripts/seo-check.mjs $(BASE) $(or $(SITE),$(BASE))

## Football data (development)
ingest: ## Import players from Wikidata: make ingest ARGS="--min-sitelinks 30 --limit 10000 --with-wikipedia"
	$(COMPOSE) exec backend python -m ingestion.run_import wikidata $(ARGS)

ingest-incremental: ## Refresh players whose Wikidata entries changed
	$(COMPOSE) exec backend python -m ingestion.run_import wikidata --incremental

features: ## Recompute player features, eligibility and difficulty tiers
	$(COMPOSE) exec backend python -m ingestion.run_import features

data-report: ## Print the data-quality report
	$(COMPOSE) exec backend python -m ingestion.run_import report

data-status: ## List recent ingestion jobs
	$(COMPOSE) exec backend python -m ingestion.run_import status

snapshot-export: ## Write staged Wikidata records to database/seeds/wikidata_snapshot.jsonl.gz
	$(COMPOSE) exec backend python -m ingestion.run_import export-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz

snapshot-import: ## Load database/seeds/wikidata_snapshot.jsonl.gz through the normal pipeline
	$(COMPOSE) exec backend python -m ingestion.run_import import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz

db-backup: ## Dump the development database to backups/
	@mkdir -p backups
	$(COMPOSE) exec -T postgres sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -Fc' > backups/dev-$(STAMP).dump
	@echo "Wrote backups/dev-$(STAMP).dump"

## Production (docker-compose.prod.yml + .env.production)
prod-config: ## Validate the production configuration
	$(PROD_COMPOSE) config -q && echo "Configuration OK"

prod-build: ## Build the production images
	$(PROD_COMPOSE) build

prod-up: ## Build (if needed) and start/upgrade the production stack (runs migrations first)
	$(PROD_COMPOSE) up -d --build

prod-down: ## Stop the production stack (volumes are kept)
	$(PROD_COMPOSE) down

prod-ps: ## Production service status
	$(PROD_COMPOSE) ps

prod-logs: ## Follow production logs: make prod-logs SERVICE=backend
	$(PROD_COMPOSE) logs -f $(SERVICE)

prod-migrate: ## Re-run database migrations
	$(PROD_COMPOSE) run --rm migrate

prod-ingest: ## Run an ingestion command: make prod-ingest ARGS="import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz"
	@test -n "$(ARGS)" || (echo 'Usage: make prod-ingest ARGS="<run_import subcommand and options>"' && exit 1)
	$(PROD_COMPOSE) --profile ingestion run --rm ingestion python -m ingestion.run_import $(ARGS)

prod-backup: ## Dump the production database to backups/
	@mkdir -p backups
	$(PROD_COMPOSE) exec -T postgres sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -Fc' > backups/prod-$(STAMP).dump
	@echo "Wrote backups/prod-$(STAMP).dump"

prod-restore: ## DESTRUCTIVE: replace the production database: make prod-restore FILE=backups/x.dump CONFIRM=yes
	@test -f "$(FILE)" || (echo 'Usage: make prod-restore FILE=<dump file> CONFIRM=yes' && exit 1)
	@test "$(CONFIRM)" = "yes" || (echo 'This replaces the production database. Re-run with CONFIRM=yes.' && exit 1)
	$(PROD_COMPOSE) stop backend worker
	$(PROD_COMPOSE) exec -T postgres sh -c 'dropdb -U "$$POSTGRES_USER" "$$POSTGRES_DB" && createdb -U "$$POSTGRES_USER" "$$POSTGRES_DB"'
	$(PROD_COMPOSE) exec -T postgres sh -c 'pg_restore -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" --no-owner --exit-on-error' < $(FILE)
	$(PROD_COMPOSE) run --rm migrate
	$(PROD_COMPOSE) start backend worker

## Free hosting (Vercel + Render + Neon, see docs/DEPLOYMENT_FREE.md)
cloud-migrate: ## Apply migrations to the hosted database: make cloud-migrate CLOUD_DATABASE_URL='postgresql://...'
	@test -n "$(CLOUD_DATABASE_URL)" || (echo "Usage: make cloud-migrate CLOUD_DATABASE_URL='<Neon direct connection string>'" && exit 1)
	@$(CLOUD_RUN) alembic upgrade head

cloud-import: ## Load database/seeds/wikidata_snapshot.jsonl.gz into the hosted database and build features
	@test -n "$(CLOUD_DATABASE_URL)" || (echo "Usage: make cloud-import CLOUD_DATABASE_URL='<Neon direct connection string>'" && exit 1)
	@test -f database/seeds/wikidata_snapshot.jsonl.gz || (echo 'No snapshot yet: run make snapshot-export first.' && exit 1)
	@$(CLOUD_RUN) alembic upgrade head
	@$(CLOUD_RUN) python -m ingestion.run_import import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
	@$(CLOUD_RUN) python -m ingestion.run_import features
	@echo "Done. Restart the Render service so the API reloads the player data."
