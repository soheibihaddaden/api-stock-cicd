# TYPE_CHECKING vaut False quand le programme tourne, et True pour les outils
# d'analyse de code (éditeur, mypy). Il sert à faire des imports "pour le typage seulement".
from typing import TYPE_CHECKING

# String = VARCHAR(n) (texte de longueur limitée) ; Text = texte de longueur illimitée.
from sqlalchemy import String, Text

# relationship : crée un lien Python entre deux modèles, au-dessus de la clé étrangère SQL.
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Cet import n'est exécuté QUE par l'éditeur/mypy, jamais au lancement du programme.
# Pourquoi ? product.py importe déjà category.py : importer product.py ici créerait
# une boucle d'imports (import circulaire) qui ferait planter Python.
if TYPE_CHECKING:
    from app.models.product import Product


# Table des catégories de produits (ex. "Informatique", "Fournitures de bureau").
class Category(Base):
    __tablename__ = "categories"

    # Clé primaire auto-incrémentée.
    id: Mapped[int] = mapped_column(primary_key=True)

    # Nom unique de la catégorie, 100 caractères maximum, indexé pour les recherches.
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)

    # Description facultative ("| None" => NULL autorisé).
    description: Mapped[str | None] = mapped_column(Text)

    # Côté "UN" d'une relation un-à-plusieurs : une catégorie possède une LISTE de produits.
    # Ce n'est PAS une colonne : SQLAlchemy fait le SELECT sur "products" quand on lit category.products.
    # "Product" est entre guillemets car la classe est définie dans un autre fichier
    # (SQLAlchemy la retrouvera plus tard par son nom).
    # back_populates="category" : relie cet attribut à Product.category, les deux côtés restent synchronisés.
    products: Mapped[list["Product"]] = relationship(back_populates="category")
