from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# On réutilise l'énumération définie avec le modèle : une seule source de vérité.
from app.models.stock_movement import MovementType


# Corps de POST /stock/movements.
class StockMovementCreate(BaseModel):
    # Produit concerné.
    product_id: int
    # Typé avec l'enum : Pydantic n'accepte que "in" ou "out", sinon 422.
    type: MovementType
    # Au moins 1 unité ("greater than 0").
    quantity: int = Field(gt=0)
    # Motif facultatif.
    reason: str | None = Field(default=None, max_length=255)


# Réponse renvoyée au client : un mouvement tel qu'enregistré en base.
class StockMovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    user_id: int
    type: MovementType
    quantity: int
    reason: str | None
    created_at: datetime
