# enum : module standard pour créer des énumérations (un ensemble FINI de valeurs possibles).
import enum
from datetime import datetime
from typing import TYPE_CHECKING

# Enum (de SQLAlchemy, à ne pas confondre avec enum.Enum de Python) : colonne qui
# n'accepte qu'une liste de valeurs.
from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Imports pour le typage uniquement (voir l'explication dans category.py).
if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.user import User


# Les deux types de mouvement possibles.
# Hériter aussi de "str" fait de chaque membre une vraie chaîne : FastAPI/Pydantic
# peuvent ainsi l'écrire directement en JSON ("in" / "out").
class MovementType(str, enum.Enum):
    # Entrée en stock : réception d'une livraison, retour client...
    IN = "in"
    # Sortie de stock : vente, casse, perte...
    OUT = "out"


# Un mouvement de stock = une ligne d'historique : quel produit, qui, combien, dans quel sens, quand, pourquoi.
class StockMovement(Base):
    __tablename__ = "stock_movements"

    # Clé primaire auto-incrémentée.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Produit concerné. ondelete="CASCADE" : si la ligne du produit est supprimée en SQL,
    # PostgreSQL supprime aussi ses mouvements.
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )

    # Utilisateur qui a enregistré le mouvement (traçabilité : on sait qui a fait quoi).
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    # Sens du mouvement. Enum(...) crée dans PostgreSQL un type ENUM nommé "movement_type".
    # Par défaut SQLAlchemy stockerait le NOM des membres ("IN"/"OUT") ; values_callable lui
    # dit de stocker plutôt leurs VALEURS ("in"/"out"), les mêmes que dans l'API.
    type: Mapped[MovementType] = mapped_column(
        Enum(
            MovementType,
            name="movement_type",
            values_callable=lambda enum_class: [member.value for member in enum_class],
        )
    )

    # Nombre d'unités déplacées (toujours positif : le sens est donné par "type").
    # Écriture courte : sans mapped_column(), SQLAlchemy déduit tout de l'annotation (INTEGER NOT NULL).
    quantity: Mapped[int]

    # Motif libre et facultatif, ex. "Livraison fournisseur", "Vente en boutique".
    reason: Mapped[str | None] = mapped_column(String(255))

    # Date du mouvement, remplie par la base.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # movement.product : l'objet Product lié (relation inverse de Product.movements).
    product: Mapped["Product"] = relationship(back_populates="movements")

    # movement.user : l'objet User lié. Relation à sens unique : pas de User.movements.
    user: Mapped["User"] = relationship()
