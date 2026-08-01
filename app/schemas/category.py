# field_validator : décorateur pour écrire sa propre règle de validation sur un champ.
from pydantic import BaseModel, ConfigDict, Field, field_validator


# Champs communs à la création et à la lecture : on les écrit une seule fois, puis on hérite.
class CategoryBase(BaseModel):
    # min_length=1 interdit la chaîne vide "".
    name: str = Field(min_length=1, max_length=100)
    # Facultatif : None par défaut.
    description: str | None = None


# Corps de POST /categories : exactement les champs de base, d'où une classe vide.
class CategoryCreate(CategoryBase):
    pass


# Corps de PATCH /categories/{id} : modification PARTIELLE, donc tous les champs sont facultatifs.
class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None

    # Le nom peut être ABSENT (on ne le modifie pas) mais pas explicitement null :
    # la colonne "name" est NOT NULL en base, un null provoquerait une erreur SQL (500).
    # Un validateur ne s'exécute que si le champ est présent dans le JSON reçu.
    @field_validator("name")
    # Les validateurs Pydantic sont des méthodes de classe (elles reçoivent cls, pas self).
    @classmethod
    def name_not_null(cls, value: str | None) -> str | None:
        # Champ envoyé avec la valeur null => on refuse (FastAPI répondra 422).
        if value is None:
            raise ValueError("le nom ne peut pas être null")
        # Sinon on renvoie la valeur (un validateur doit toujours renvoyer la valeur à garder).
        return value


# Réponse renvoyée au client : les champs de base + l'id généré par la base.
class CategoryRead(CategoryBase):
    # Permet de construire ce schéma depuis un objet SQLAlchemy (voir UserRead).
    model_config = ConfigDict(from_attributes=True)

    id: int
