# datetime : type Python qui représente une date + une heure.
from datetime import datetime

# Types de colonnes SQL (DateTime, String) et func, qui donne accès aux fonctions SQL (ex. NOW()).
from sqlalchemy import DateTime, String, func
# Mapped[...] : annotation qui déclare une colonne et son type Python.
# mapped_column(...) : précise les détails SQL de la colonne (taille, unicité, index...).
from sqlalchemy.orm import Mapped, mapped_column

# Notre classe mère commune.
from app.db.base import Base


# Un modèle = une classe Python = une table SQL. Une instance de la classe = une ligne de la table.
class User(Base):
    # Nom de la table dans PostgreSQL.
    __tablename__ = "users"

    # Clé primaire : identifiant unique, entier auto-incrémenté par PostgreSQL (1, 2, 3...).
    # SQLAlchemy déduit le type SQL (INTEGER) de l'annotation Mapped[int].
    id: Mapped[int] = mapped_column(primary_key=True)

    # VARCHAR(255). unique=True : deux comptes ne peuvent pas avoir le même e-mail.
    # index=True : crée un index pour retrouver vite un utilisateur par e-mail (au login).
    # Mapped[str] SANS "| None" => colonne NOT NULL (valeur obligatoire).
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)

    # "str | None" => la colonne accepte NULL (nom facultatif).
    full_name: Mapped[str | None] = mapped_column(String(255))

    # On ne stocke JAMAIS un mot de passe en clair : seulement son empreinte (hash).
    hashed_password: Mapped[str] = mapped_column(String(255))

    # Compte actif ? default=True : valeur que SQLAlchemy utilise si on ne précise rien.
    # Le type SQL BOOLEAN est déduit de Mapped[bool].
    is_active: Mapped[bool] = mapped_column(default=True)

    # Administrateur ? Seuls les admins peuvent gérer le catalogue (produits, catégories).
    is_admin: Mapped[bool] = mapped_column(default=False)

    # Date de création du compte.
    # DateTime(timezone=True) => type PostgreSQL "TIMESTAMP WITH TIME ZONE".
    # server_default=func.now() => c'est la BASE qui remplit la valeur avec NOW() lors de l'INSERT.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
