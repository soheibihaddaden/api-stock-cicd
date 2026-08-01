# Point d'entrée de l'application : c'est ce fichier que lance uvicorn ("app.main:app").

# asynccontextmanager : transforme une fonction avec "yield" en gestionnaire de contexte
# asynchrone (quelque chose qui a un "avant" et un "après").
from contextlib import asynccontextmanager

# FastAPI : la classe de l'application elle-même.
from fastapi import FastAPI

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


# Route de santé ("health check") : permet de vérifier que l'API répond
# (utile pour un outil de supervision, un load balancer ou Docker).
@app.get("/health", tags=["Santé"])
# "-> dict[str, str]" : la fonction renvoie un dictionnaire dont les clés et valeurs sont des textes.
def health() -> dict[str, str]:
    # Un dict Python est converti automatiquement en JSON : {"status": "ok"}
    return {"status": "ok"}
