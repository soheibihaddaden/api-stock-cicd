from datetime import datetime

# BaseModel : classe de base de tous les schémas Pydantic.
# ConfigDict : configuration d'un schéma. EmailStr : chaîne dont le format e-mail est vérifié.
# Field : ajoute des contraintes à un champ (longueur min/max, valeur min/max...).
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# Données envoyées par le client pour créer un compte (corps JSON de POST /auth/register).
# Si une contrainte n'est pas respectée, FastAPI répond automatiquement 422 avec le détail de l'erreur.
class UserCreate(BaseModel):
    # Doit ressembler à une adresse e-mail valide.
    email: EmailStr
    # Mot de passe EN CLAIR : il n'existe qu'en entrée, il sera haché avant d'être stocké.
    # Entre 8 et 128 caractères.
    password: str = Field(min_length=8, max_length=128)
    # Champ facultatif : s'il est absent du JSON, il vaut None.
    full_name: str | None = Field(default=None, max_length=255)


# Données RENVOYÉES au client. Remarque : aucun champ mot de passe ou hash => jamais exposé.
class UserRead(BaseModel):
    # from_attributes=True : Pydantic sait lire les attributs d'un objet (user.email, user.id...)
    # et pas seulement les clés d'un dict. C'est ce qui permet à une route de "return user"
    # avec un objet SQLAlchemy : FastAPI le convertit en UserRead, puis en JSON.
    model_config = ConfigDict(from_attributes=True)

    # Les champs listés ici (et seulement eux) apparaîtront dans la réponse JSON.
    id: int
    email: EmailStr
    full_name: str | None
    is_active: bool
    is_admin: bool
    # Pydantic écrit les datetime en JSON au format ISO 8601, ex. "2026-10-15T14:08:00Z".
    created_at: datetime
