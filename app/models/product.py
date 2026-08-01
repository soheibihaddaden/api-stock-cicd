from datetime import datetime
# Decimal : nombre décimal EXACT. Un float a des erreurs d'arrondi (0.1 + 0.2 = 0.30000000000000004),
# ce qui est inacceptable pour de l'argent : on utilise donc Decimal pour les prix.
from decimal import Decimal
from typing import TYPE_CHECKING

# CheckConstraint : règle vérifiée par la base elle-même ; ForeignKey : clé étrangère ;
# Numeric : nombre décimal SQL ; les autres ont déjà été vus dans user.py et category.py.
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Imports pour le typage uniquement (voir l'explication dans category.py).
if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.stock_movement import StockMovement


# Table des produits stockés.
class Product(Base):
    __tablename__ = "products"

    # __table_args__ : options au niveau de la TABLE (et non d'une seule colonne).
    # Ici, un filet de sécurité : même en cas de bug dans le code Python, PostgreSQL
    # refusera toujours d'enregistrer une quantité négative.
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_products_quantity_non_negative"),
    )

    # Clé primaire auto-incrémentée.
    id: Mapped[int] = mapped_column(primary_key=True)

    # SKU (Stock Keeping Unit) : référence unique de l'article, ex. "CLAV-001".
    sku: Mapped[str] = mapped_column(String(50), unique=True, index=True)

    # Nom du produit, indexé car on fait des recherches dessus.
    name: Mapped[str] = mapped_column(String(200), index=True)

    # Description facultative.
    description: Mapped[str | None] = mapped_column(Text)

    # NUMERIC(10, 2) : 10 chiffres au total, dont 2 après la virgule (max 99 999 999.99).
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    # Quantité actuellement en stock. Règle métier : elle n'est modifiée QUE par des
    # mouvements de stock (entrées/sorties), jamais directement.
    quantity: Mapped[int] = mapped_column(default=0)

    # Seuil d'alerte : quand quantity <= min_quantity, le produit est en "stock bas".
    min_quantity: Mapped[int] = mapped_column(default=0)

    # Clé étrangère : cette colonne contient l'id d'une ligne de la table "categories".
    # ondelete="RESTRICT" : PostgreSQL refuse de supprimer une catégorie encore utilisée.
    # "int | None" : un produit peut ne pas avoir de catégorie.
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )

    # Date de création, remplie par la base (NOW()).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Date de dernière modification.
    # onupdate=func.now() : à chaque UPDATE de la ligne, SQLAlchemy remet la date à NOW().
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Côté "PLUSIEURS" de la relation : product.category donne l'objet Category (ou None).
    category: Mapped["Category | None"] = relationship(back_populates="products")

    # Historique des mouvements du produit (product.movements = liste de StockMovement).
    # cascade="all, delete-orphan" : supprimer le produit supprime aussi ses mouvements.
    # (Choix de simplicité : une vraie application garderait souvent l'historique.)
    movements: Mapped[list["StockMovement"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
