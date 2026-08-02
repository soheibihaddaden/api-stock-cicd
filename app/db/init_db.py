from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine

# Importer User charge aussi le package app.models, donc TOUS les modèles :
# ils sont ainsi enregistrés dans Base.metadata avant create_all() ci-dessous.
from app.models import User


# Prépare la base au démarrage de l'API.
def init_db() -> None:
    # Crée les tables qui n'existent pas encore (l'équivalent de CREATE TABLE IF NOT EXISTS).
    # Limite : create_all ne MODIFIE jamais une table existante (ajout de colonne, etc.).
    # Pour faire évoluer le schéma d'une vraie application, on utilise un outil de
    # migrations comme Alembic (voir la section "Pour aller plus loin" du README).
    Base.metadata.create_all(bind=engine)

    # Si aucun administrateur n'est configuré dans .env, on s'arrête ici.
    if not settings.FIRST_ADMIN_EMAIL or not settings.FIRST_ADMIN_PASSWORD:
        return

    # Ici on n'est pas dans une requête HTTP (pas de Depends) : on ouvre une session nous-mêmes.
    # Le "with" la ferme automatiquement à la fin du bloc.
    with SessionLocal() as db:
        # L'admin existe-t-il déjà ? (Au 2e démarrage, oui : on ne le recrée pas.)
        admin = db.scalar(select(User).where(User.email == settings.FIRST_ADMIN_EMAIL))
        # Il n'existe pas : on le crée.
        if admin is None:
            db.add(
                User(
                    email=settings.FIRST_ADMIN_EMAIL,
                    full_name="Administrateur",
                    hashed_password=hash_password(settings.FIRST_ADMIN_PASSWORD),
                    # C'est le seul endroit du code où un compte devient administrateur.
                    is_admin=True,
                )
            )
            # Valide l'INSERT.
            db.commit()
