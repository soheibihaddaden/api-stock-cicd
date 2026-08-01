from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# Champs communs à la création et à la lecture d'un produit.
class ProductBase(BaseModel):
    # Référence unique de l'article.
    sku: str = Field(min_length=1, max_length=50)
    # Nom du produit.
    name: str = Field(min_length=1, max_length=200)
    # Description facultative.
    description: str | None = None
    # gt=0 : strictement supérieur à 0 ("greater than").
    # max_digits / decimal_places : cohérent avec la colonne NUMERIC(10, 2) de la base.
    # Remarque : dans les réponses JSON, Pydantic écrit un Decimal sous forme de texte ("19.99")
    # pour ne perdre aucune précision.
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    # ge=0 : supérieur ou égal à 0 ("greater or equal").
    min_quantity: int = Field(default=0, ge=0)
    # Catégorie facultative (id d'une catégorie existante).
    category_id: int | None = None


# Corps de POST /products : on peut fixer un stock initial (0 par défaut).
# Ensuite, le stock ne change plus QUE via les mouvements (POST /stock/movements).
class ProductCreate(ProductBase):
    quantity: int = Field(default=0, ge=0)


# Corps de PATCH /products/{id} : tous les champs facultatifs.
# La quantité n'y figure volontairement PAS : si le client l'envoie, Pydantic l'ignore
# (par défaut, les champs inconnus sont ignorés).
class ProductUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    min_quantity: int | None = Field(default=None, ge=0)
    # category_id peut être mis à null volontairement (= retirer le produit de sa catégorie).
    category_id: int | None = None

    # Un même validateur peut surveiller plusieurs champs : ceux qui sont NOT NULL en base.
    # (description et category_id ne sont pas listés : null est autorisé pour eux.)
    @field_validator("sku", "name", "price", "min_quantity")
    @classmethod
    def not_null(cls, value):
        # Champ présent dans le JSON mais égal à null => erreur 422.
        if value is None:
            raise ValueError("ce champ ne peut pas être null")
        return value


# Réponse renvoyée au client.
class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quantity: int
    created_at: datetime
    updated_at: datetime
