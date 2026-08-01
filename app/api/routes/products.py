from typing import Annotated

# Query : déclare un paramètre lu dans l'URL après le "?" (ex. /products?search=clavier),
# avec des contraintes (min, max, longueur...).
from fastapi import APIRouter, Depends, HTTPException, Query, status
# or_ : combine deux conditions SQL avec OU.
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentAdmin, SessionDep, get_current_admin, get_current_user
# On réutilise la fonction utilitaire écrite pour les catégories.
from app.api.routes.categories import get_category_or_404
from app.models import MovementType, Product, StockMovement
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate

# Toutes les routes produits exigent d'être connecté.
router = APIRouter(
    prefix="/products",
    tags=["Produits"],
    dependencies=[Depends(get_current_user)],
)


# Récupère un produit par son id ou renvoie une erreur 404.
def get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produit introuvable")
    return product


# GET /products : liste paginée, avec recherche texte et filtre par catégorie (tous facultatifs).
@router.get("", response_model=list[ProductRead])
def list_products(
    db: SessionDep,
    # Un paramètre de fonction qui n'est ni dans le chemin ni un schéma Pydantic devient
    # automatiquement un paramètre de requête (query string). "= None" : facultatif.
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: int | None = None,
    # Pagination : skip = nombre d'éléments à sauter, limit = nombre maximum à renvoyer.
    # ge=0 : skip >= 0 ; ge=1, le=100 : limit entre 1 et 100 (sinon 422).
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    # On part d'une requête de base, puis on ajoute les filtres demandés un par un.
    # Une requête SQLAlchemy n'est exécutée que lorsqu'on la passe à db.scalars().
    query = select(Product)
    # Une chaîne non vide est "vraie" : le filtre ne s'applique que si search est fourni.
    if search:
        # % = "n'importe quelle suite de caractères" : "%clav%" trouve "Clavier", "Mon clavier"...
        pattern = f"%{search}%"
        # ilike : LIKE insensible à la casse. On cherche dans le nom OU dans le SKU.
        query = query.where(or_(Product.name.ilike(pattern), Product.sku.ilike(pattern)))
    # "is not None" plutôt que "if category_id" : l'id 0 serait sinon considéré comme absent.
    if category_id is not None:
        query = query.where(Product.category_id == category_id)
    # Tri par id (ordre stable entre deux pages), puis OFFSET skip LIMIT limit en SQL.
    query = query.order_by(Product.id).offset(skip).limit(limit)
    return db.scalars(query).all()


# GET /products/low-stock : produits dont la quantité est au niveau du seuil d'alerte ou en dessous.
# IMPORTANT : cette route doit être déclarée AVANT "/{product_id}". FastAPI teste les routes
# dans l'ordre : sinon "low-stock" serait pris pour un product_id, et comme ce n'est pas
# un entier, la requête échouerait avec une erreur 422.
@router.get("/low-stock", response_model=list[ProductRead])
def list_low_stock_products(db: SessionDep):
    # Comparaison entre deux COLONNES de la même ligne : WHERE quantity <= min_quantity.
    # Tri par quantité croissante : les produits les plus critiques d'abord.
    query = (
        select(Product)
        .where(Product.quantity <= Product.min_quantity)
        .order_by(Product.quantity, Product.id)
    )
    return db.scalars(query).all()


# POST /products : création d'un produit (admin).
# Ici on a BESOIN de l'objet admin (pour tracer le stock initial) : on le reçoit en paramètre
# au lieu d'utiliser dependencies=[...].
@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(product_in: ProductCreate, db: SessionDep, admin: CurrentAdmin):
    # Le SKU doit être unique.
    if db.scalar(select(Product).where(Product.sku == product_in.sku)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ce SKU existe déjà")
    # Si une catégorie est indiquée, elle doit exister (sinon 404).
    if product_in.category_id is not None:
        get_category_or_404(db, product_in.category_id)
    # Crée l'objet Product à partir de tous les champs du schéma (voir create_category).
    product = Product(**product_in.model_dump())
    db.add(product)
    # Si un stock initial est fourni, on l'enregistre aussi comme un mouvement d'entrée :
    # ainsi, l'historique des mouvements explique toujours la quantité en stock.
    if product.quantity > 0:
        db.add(
            StockMovement(
                # On passe les OBJETS (et non des ids) grâce aux relationships : le produit n'a
                # pas encore d'id, SQLAlchemy insère d'abord le produit puis remplit product_id.
                product=product,
                user=admin,
                type=MovementType.IN,
                quantity=product.quantity,
                reason="Stock initial",
            )
        )
    # Un seul commit pour le produit ET son mouvement : tout est enregistré, ou rien.
    db.commit()
    db.refresh(product)
    return product


# GET /products/{product_id} : un seul produit.
@router.get("/{product_id}", response_model=ProductRead)
def read_product(product_id: int, db: SessionDep):
    return get_product_or_404(db, product_id)


# PATCH /products/{product_id} : modification partielle (admin). La quantité n'est pas modifiable ici.
@router.patch(
    "/{product_id}",
    response_model=ProductRead,
    dependencies=[Depends(get_current_admin)],
)
def update_product(product_id: int, product_in: ProductUpdate, db: SessionDep):
    product = get_product_or_404(db, product_id)
    # Seulement les champs envoyés par le client (voir update_category).
    update_data = product_in.model_dump(exclude_unset=True)
    # Nouveau SKU : il ne doit pas appartenir à un autre produit.
    if "sku" in update_data and update_data["sku"] != product.sku:
        if db.scalar(select(Product).where(Product.sku == update_data["sku"])) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ce SKU existe déjà")
    # .get() renvoie None si la clé est absente. Nouvelle catégorie non nulle => elle doit exister.
    if update_data.get("category_id") is not None:
        get_category_or_404(db, update_data["category_id"])
    # Applique chaque modification sur l'objet.
    for field, value in update_data.items():
        setattr(product, field, value)
    # UPDATE en base ; updated_at est mis à jour automatiquement (onupdate=func.now()).
    db.commit()
    db.refresh(product)
    return product


# DELETE /products/{product_id} : suppression (admin). Ses mouvements sont supprimés en cascade.
@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_product(product_id: int, db: SessionDep) -> None:
    product = get_product_or_404(db, product_id)
    db.delete(product)
    db.commit()
