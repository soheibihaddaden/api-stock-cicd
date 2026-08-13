# Pipeline CI/CD pour l'API de gestion de stock

[![CI/CD](https://github.com/soheibihaddaden/api-stock-cicd/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/soheibihaddaden/api-stock-cicd/actions/workflows/ci-cd.yml)

Pipeline **GitHub Actions** complet pour une API REST FastAPI + PostgreSQL :
à chaque push, le code est **linté**, **testé**, l'image Docker est **construite**,
**scannée par Trivy** puis **publiée sur GHCR** ; sur `main`, elle est **déployée
automatiquement en staging** sur une VM, puis **en production après validation manuelle**.

| | |
|---|---|
| **Outils** | GitHub Actions · Docker (Buildx) · Trivy · GHCR · ruff · PyTest · SSH + Docker Compose |
| **Application** | API de gestion de stock (FastAPI, SQLAlchemy 2.0, PostgreSQL 17, JWT) |
| **Image** | `ghcr.io/soheibihaddaden/api-stock-cicd` (multi-étapes, non root, healthcheck) |
| **Garanties** | image publiée seulement si scannée · déploiement par digest · rollback automatique |

---

## Le pipeline

```
 push / pull request                        push sur main uniquement
 ┌──────────┐  ┌──────────────────┐   ┌───────────────────────────┐   ┌─────────┐   ┌─────────────┐
 │   lint   │  │      tests       │   │          image            │   │ staging │   │ production  │
 │  ruff    │  │ pytest + Postgres│ → │ build → Trivy → push GHCR │ → │  auto   │ → │ validation  │
 │          │  │ couverture ≥ 85 %│   │  (SARIF → onglet Security)│   │         │   │  manuelle   │
 └──────────┘  └──────────────────┘   └───────────────────────────┘   └─────────┘   └─────────────┘
```

| Job | Ce qu'il fait | Le pipeline s'arrête si… |
|---|---|---|
| **lint** | `ruff check` (style, bugs probables, règles de sécurité *bandit*) et `ruff format --check` | une règle est violée ou un fichier est mal formaté |
| **tests** | 41 tests PyTest sur un vrai **PostgreSQL 17** (conteneur de service), rapport de couverture et JUnit en artefact | un test échoue ou la couverture passe sous 85 % |
| **image** | build Buildx avec cache GitHub Actions, scan **Trivy**, rapport SARIF dans l'onglet *Security*, puis push sur **GHCR** (sur `main` seulement) | Trivy trouve une faille **HIGH/CRITICAL corrigeable** |
| **staging** | déploiement automatique sur la VM de staging, vérification de santé et de version | la nouvelle version ne répond pas → **rollback** |
| **production** | même déploiement, après clic **« Approve and deploy »** (environnement protégé) | idem |

Les branches et les pull requests passent par **lint → tests → image (build + scan)**
mais ne publient ni ne déploient rien.

## L'image Docker

- **Multi-étapes** : une étape `builder` installe les dépendances dans un venv,
  l'image finale ne reçoit que ce venv et le code (ni outils de build, ni pip).
- **Utilisateur non root** (uid 10001), correctifs Debian appliqués au build.
- **HEALTHCHECK** sur `/health` ; `/ready` vérifie en plus la connexion à PostgreSQL.
- **Version embarquée** : `APP_VERSION` = SHA court du commit, renvoyé par `/health`.
- **Métriques Prometheus** sur `/metrics` (utilisées par le projet Kubernetes).

Tags publiés : `sha-<commit>` (chaque commit de main), `main`, `latest`.
Le déploiement n'utilise pourtant **aucun tag** : il désigne l'image par son **digest**
(`ghcr.io/...@sha256:…`), c'est-à-dire exactement l'image qui vient d'être scannée.

## Sécurité de la chaîne

| Mesure | Pourquoi |
|---|---|
| Actions tierces **épinglées par SHA** (`uses: x@<sha> # v7.0.1`) | un tag peut être déplacé vers du code malveillant, un SHA non |
| `permissions:` minimales, par job | le jeton d'un job de lint ne peut ni pousser d'image ni écrire dans le dépôt |
| `persist-credentials: false` | le jeton GitHub ne reste pas sur le disque du runner |
| Valeurs passées par `env:` dans les scripts | protection contre l'injection de commandes dans les workflows |
| Scan bloquant **avant** le push | une image vulnérable n'atteint jamais le registre |
| Secrets envoyés à la VM par l'entrée standard SSH, `.env` en `600` | ils n'apparaissent ni dans `ps`, ni dans les logs, ni dans l'image |
| Environnement `production` protégé | personne ne déploie en production sans validation humaine |
| Contrôle `ruff` des règles *bandit* (`S`) | secrets en dur, appels dangereux… détectés dès le lint |

`--ignore-unfixed` : une faille sans correctif publié ne bloque pas le pipeline (on ne
peut rien faire de plus que surveiller) ; elle reste visible dans l'onglet *Security*.

## Le déploiement

`deploy/deploy.sh <environnement> <image>`, lancé par le job ou à la main :

```
 runner GitHub ──SSH──▶ VM (utilisateur deploy, Docker + Compose)
   1. copie deploy/docker-compose.yml                ~/api-stock/docker-compose.yml
   2. secrets de l'environnement (stdin, umask 077)  ~/api-stock/.env
   3. docker login ghcr.io (jeton du job, déconnecté à la fin)
   4. docker compose pull + up --wait                API + PostgreSQL (volume persistant)
      └─ /ready OK et /health annonce la bonne version ?
           oui → on mémorise l'image dans .image-deployee
           non → logs + ROLLBACK vers l'image précédente, le job échoue
```

Sur la VM, l'API n'écoute que sur `127.0.0.1:8000` : c'est **Nginx en HTTPS** qui la
publie (voir le projet [infra-aws-terraform-ansible](https://github.com/soheibihaddaden/infra-aws-terraform-ansible),
qui crée et configure ces VM).

### Brancher une vraie VM

Dans **Settings › Environments**, pour `staging` puis `production` :

| Type | Nom | Valeur |
|---|---|---|
| Secret | `SSH_HOST` | adresse de la VM |
| Secret | `SSH_PRIVATE_KEY` | clé privée de l'utilisateur `deploy` |
| Secret | `SSH_KNOWN_HOSTS` | sortie de `ssh-keyscan <vm>` (conseillé : SSH strict) |
| Secret | `POSTGRES_PASSWORD` | mot de passe de la base |
| Secret | `SECRET_KEY` | clé de signature des JWT (`openssl rand -hex 32`) |
| Variable | `SSH_USER` / `SSH_PORT` | défaut `deploy` / `22` |
| Variable | `APP_URL` | ex. `https://staging.exemple.fr` (test de fumée final) |
| Règle | *Required reviewers* (production) | la validation manuelle |

Tant que `SSH_HOST` n'est pas défini, le job de déploiement le signale dans le
résumé du pipeline et ne tente rien.

## Tester en local

```bash
make installer          # venv + dépendances de développement
make lint               # = job lint
make tests              # = job tests (PostgreSQL jetable dans Docker)
make scan               # = build + Trivy avec les règles du pipeline
make test-deploiement   # déploiement de bout en bout sur 2 VM simulées
make aide               # toutes les commandes
```

`make test-deploiement` monte un **registre local** et deux **« VM » simulées**
(conteneurs SSH + Docker-in-Docker, `scripts/vm-locale/`), puis lance le **vrai**
`deploy/deploy.sh` contre elles :

```
==> 1. Premier déploiement en staging (v1)
    OK staging sert la v1
    OK catégorie « Créée en v1 » enregistrée
==> 2. Mise à jour de staging (v2)
    OK staging sert la v2 et la base a conservé ses données
==> 3. Image cassée (v3) : le déploiement doit échouer et revenir à la v2
    |     container api-stock-api-1 is unhealthy
    |     ROLLBACK vers registre:5000/api-stock-cicd:v2
    OK échec détecté, rollback automatique : staging sert toujours la v2
==> 3 bis. Version inattendue : l'image v1 annoncée comme v2 doit être refusée
    OK version incohérente détectée, retour à la v2
==> 4. Promotion de la v2 en production
    OK production sert la v2
==> 5. Sécurité des secrets sur la VM
    OK .env en 600, API joignable seulement en local (derrière Nginx)

Tous les tests de déploiement sont passés.
```

## Arborescence

```
api-stock-cicd/
├── .github/workflows/
│   ├── ci-cd.yml               # le pipeline : lint, tests, image, staging, production
│   └── deploiement.yml         # workflow réutilisable : déploiement d'un environnement
├── app/                        # l'API FastAPI (+ /health, /ready, /metrics)
├── tests/                      # 41 tests PyTest
├── deploy/
│   ├── docker-compose.yml      # ce qui tourne sur la VM (image du registre + PostgreSQL)
│   └── deploy.sh               # déploiement SSH, contrôle de santé, rollback
├── scripts/
│   ├── vm-locale/              # « VM » de test : SSH + Docker-in-Docker
│   └── test-deploiement-local.sh
├── Dockerfile                  # multi-étapes, non root, healthcheck
├── docker-compose.yml          # développement local (build)
├── Makefile                    # les étapes du pipeline, en local
├── pyproject.toml              # configuration de ruff
└── requirements*.txt
```

## Suite

Ce dépôt est le premier d'une série de trois :
1. **api-stock-cicd** (ce dépôt) : intégration et livraison continues ;
2. [infra-aws-terraform-ansible](https://github.com/soheibihaddaden/infra-aws-terraform-ansible) :
   les VM et la base sur AWS (Terraform), leur configuration (Ansible) ;
3. [k8s-gitops-monitoring](https://github.com/soheibihaddaden/k8s-gitops-monitoring) :
   la même image sur Kubernetes, déployée par ArgoCD et supervisée par Prometheus/Grafana.
