# syntax=docker/dockerfile:1
# Dockerfile : la "recette" de l'image Docker de l'API, construite par le pipeline CI/CD.
#
# Build MULTI-ÉTAPES : une 1re image ("builder") installe les dépendances, une 2e image
# ("runtime"), propre et légère, ne reçoit que le résultat. Les outils de build ne partent
# donc jamais en production : image plus petite et moins de failles à scanner par Trivy.

# ============================ Étape 1 : builder ============================
# Image de départ : Python 3.12 sur Debian "slim". "AS builder" donne un nom à l'étape.
FROM python:3.12-slim AS builder

# Pas de cache pip (image plus légère) et pas de vérification de nouvelle version de pip.
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Un environnement virtuel dans /opt/venv : toutes les dépendances au même endroit,
# faciles à copier d'un bloc dans l'étape suivante.
RUN python -m venv /opt/venv
# Mettre le venv en tête du PATH = "activer" l'environnement pour les commandes suivantes.
ENV PATH="/opt/venv/bin:$PATH"

# On copie D'ABORD requirements.txt seul : tant qu'il ne change pas, Docker (et le cache
# GitHub Actions du pipeline) réutilise la couche d'installation, la plus lente du build.
COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
    # pip ne sert qu'à installer : on le retire du venv avant de le copier dans l'image finale.
    && pip uninstall -y pip

# ============================ Étape 2 : runtime ============================
FROM python:3.12-slim AS runtime

# Version de l'application, passée par le pipeline : --build-arg APP_VERSION=<sha du commit>.
ARG APP_VERSION=dev

# Correctifs de sécurité Debian publiés depuis la construction de l'image de base :
# sans eux, Trivy signalerait des failles déjà corrigées. On vide ensuite le cache apt.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# pip n'est pas utile pour FAIRE TOURNER l'API : on le retire aussi de l'image de base
# (moins de code embarqué = moins de vulnérabilités possibles).
RUN python -m pip uninstall -y pip

# Utilisateur sans privilèges, avec un identifiant fixe (10001) : si l'API était piratée,
# l'attaquant ne serait pas root dans le conteneur.
RUN useradd --create-home --uid 10001 appuser

# PYTHONDONTWRITEBYTECODE : pas de fichiers .pyc ; PYTHONUNBUFFERED : logs affichés immédiatement.
# PATH : le venv copié depuis le builder ; APP_VERSION : lue par l'API (app/core/config.py).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_VERSION=${APP_VERSION}

WORKDIR /app

# On récupère les dépendances installées à l'étape 1, puis le code de l'API.
COPY --from=builder /opt/venv /opt/venv
COPY app ./app

# Étiquettes standard OCI : le registre GHCR relie l'image au dépôt GitHub grâce à "source".
LABEL org.opencontainers.image.title="api-stock-cicd" \
      org.opencontainers.image.description="API REST de gestion de stock (FastAPI + PostgreSQL)" \
      org.opencontainers.image.source="https://github.com/soheibihaddaden/api-stock-cicd" \
      org.opencontainers.image.version="${APP_VERSION}"

# À partir d'ici, tout s'exécute avec l'utilisateur non root.
USER 10001

# Port d'écoute de l'API (documentation ; c'est docker compose qui publie le port).
EXPOSE 8000

# Contrôle de santé intégré à l'image : Docker appelle /health toutes les 10 s.
# Pas de curl dans l'image slim : on utilise Python lui-même pour faire la requête HTTP.
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Démarrage : uvicorn sert l'application app/main.py:app sur toutes les interfaces.
# --proxy-headers : derrière Nginx (projet Terraform/Ansible), l'API voit l'IP et le
# protocole (https) du vrai client, transmis par le reverse proxy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
