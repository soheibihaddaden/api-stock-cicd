# Point d'entrée de l'application : c'est ce fichier que lance uvicorn ("app.main:app").

# asynccontextmanager : transforme une fonction avec "yield" en gestionnaire de contexte
# asynchrone (quelque chose qui a un "avant" et un "après").
from contextlib import asynccontextmanager

# FastAPI : la classe de l'application ; HTTPException : renvoyer une erreur HTTP propre.
from fastapi import FastAPI, HTTPException

# Instrumentator : mesure automatiquement chaque requête (nombre, durée, code HTTP)
# et publie ces mesures au format Prometheus sur /metrics.
from prometheus_fastapi_instrumentator import Instrumentator

# text : écrire une requête SQL brute ; SQLAlchemyError : toute erreur de base de données.
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

# SessionDep : "donne-moi une session de base de données" (voir app/api/deps.py).
from app.api.deps import SessionDep

# Les modules de routes (chacun contient un objet "router").
from app.api.routes import auth, categories, products, stock
from app.core.config import settings
from app.db.init_db import init_db
from app.db.session import engine


# "Lifespan" (durée de vie) : le code AVANT yield s'exécute au démarrage du serveur,
# le code APRÈS yield à son arrêt.
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Démarrage : création des tables + du compte admin.
    init_db()
    # Ici, le serveur tourne et répond aux requêtes...
    yield
    # Arrêt : on ferme proprement toutes les connexions du pool vers PostgreSQL.
    engine.dispose()


# Création de l'application. title / description / version apparaissent dans la doc Swagger.
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="API REST de gestion de stock : produits, catégories et mouvements de stock.",
    version="1.0.0",
    lifespan=lifespan,
)

# On branche chaque routeur sur l'application : ses routes deviennent accessibles.
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(stock.router)

# Métriques Prometheus : instrument() ajoute la mesure de chaque requête,
# expose() crée la route GET /metrics (cachée de la doc Swagger, ce n'est pas une route métier).
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


# Route de santé ("liveness") : répond tant que le processus tourne, SANS toucher à la base.
# Docker, Kubernetes ou un load balancer l'appellent pour savoir si l'API est vivante.
@app.get("/health", tags=["Santé"])
# "-> dict[str, str]" : la fonction renvoie un dictionnaire dont les clés et valeurs sont des textes.
def health() -> dict[str, str]:
    # La version permet au déploiement de vérifier que c'est bien la NOUVELLE image qui répond.
    return {"status": "ok", "version": settings.APP_VERSION}


# Route de disponibilité ("readiness") : l'API est-elle prête à servir des requêtes,
# c'est-à-dire PostgreSQL est-il joignable ? Utilisée après un déploiement et par Kubernetes.
@app.get("/ready", tags=["Santé"])
def ready(db: SessionDep) -> dict[str, str]:
    try:
        # La requête la plus simple possible : si elle passe, la base répond.
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # 503 = "service indisponible" : l'API tourne, mais ne peut pas travailler.
        raise HTTPException(status_code=503, detail="Base de données injoignable") from None
    return {"status": "ready"}
