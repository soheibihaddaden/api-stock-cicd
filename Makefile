# Makefile : raccourcis pour rejouer EN LOCAL les mêmes étapes que le pipeline CI/CD.
# Liste des commandes : make aide

# Variables modifiables en ligne de commande, ex. : make scan IMAGE=mon-image:test
IMAGE ?= api-stock-cicd:local
TEST_DB_PORT ?= 55432
VENV ?= .venv

# .PHONY : ces cibles sont des commandes, pas des fichiers à fabriquer.
.PHONY: aide installer lint format tests image scan ci demarrer arreter test-deploiement

aide: ## Affiche cette aide
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  make %-18s %s\n", $$1, $$2}'

installer: ## Crée le venv et installe les dépendances de développement
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -r requirements-dev.txt

lint: ## Job "lint" : ruff check + vérification du formatage
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .

format: ## Corrige automatiquement le lint et le formatage
	$(VENV)/bin/ruff check --fix .
	$(VENV)/bin/ruff format .

# PostgreSQL jetable dans Docker (supprimé à la fin grâce à --rm et "docker stop").
# pg_isready -h 127.0.0.1 attend le VRAI serveur : pendant l'initialisation,
# l'image démarre un serveur temporaire qui n'écoute pas encore sur le réseau.
tests: ## Job "tests" : pytest + couverture sur un PostgreSQL jetable
	docker run -d --rm --name stock-pg-tests -e POSTGRES_USER=stock -e POSTGRES_PASSWORD=stock_password \
		-e POSTGRES_DB=stock_db_test -p 127.0.0.1:$(TEST_DB_PORT):5432 postgres:17-alpine >/dev/null
	until docker exec stock-pg-tests pg_isready -h 127.0.0.1 -U stock -d stock_db_test >/dev/null 2>&1; do sleep 1; done
	TEST_DATABASE_URL=postgresql+psycopg://stock:stock_password@localhost:$(TEST_DB_PORT)/stock_db_test \
		$(VENV)/bin/pytest --cov=app --cov-report=term-missing --cov-fail-under=85; \
		statut=$$?; docker stop stock-pg-tests >/dev/null; exit $$statut

image: ## Job "image" : build de l'image Docker
	docker build --build-arg APP_VERSION=$$(git rev-parse --short=7 HEAD 2>/dev/null || echo dev) -t $(IMAGE) .

scan: image ## Scan Trivy avec les mêmes règles que le pipeline
	trivy image --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1 $(IMAGE)

ci: lint tests scan ## Toute la partie CI du pipeline, en local

demarrer: ## Lance l'API + PostgreSQL en local (http://localhost:8000/docs)
	docker compose up -d --build

arreter: ## Arrête l'API locale
	docker compose down

test-deploiement: ## Déploiement de bout en bout sur 2 VM simulées (staging, production)
	./scripts/test-deploiement-local.sh
