from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep, get_current_user
from app.models import MovementType, Product, StockMovement
from app.schemas.stock_movement import StockMovementCreate, StockMovementRead

# Toutes les routes de stock exigent d'être connecté (mais PAS d'être admin :
# un employé doit pouvoir enregistrer une réception ou une vente).
router = APIRouter(
    prefix="/stock",
    tags=["Stock"],
    dependencies=[Depends(get_current_user)],
)


# POST /stock/movements : enregistre une entrée ou une sortie de stock.
@router.post(
    "/movements",
    response_model=StockMovementRead,
    status_code=status.HTTP_201_CREATED,
)
# current_user: CurrentUser => on récupère l'utilisateur pour savoir QUI fait le mouvement.
# get_current_user est déjà déclaré sur le routeur : FastAPI met le résultat d'une dépendance
# en cache pendant une requête, il ne sera donc exécuté qu'UNE fois.
def create_movement(movement_in: StockMovementCreate, db: SessionDep, current_user: CurrentUser):
    # with_for_update() => "SELECT ... FOR UPDATE" : verrouille la ligne du produit jusqu'au commit.
    # Si deux personnes retirent du stock au même moment, la 2e attend que la 1re ait terminé,
    # puis lit la quantité à jour. Sans ce verrou, les deux pourraient lire "1 en stock"
    # et vendre toutes les deux la dernière unité (on appelle ça une "race condition").
    product = db.scalar(
        select(Product).where(Product.id == movement_in.product_id).with_for_update()
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produit introuvable")

    # Sortie de stock : on vérifie qu'il y a assez d'unités.
    if movement_in.type == MovementType.OUT:
        if movement_in.quantity > product.quantity:
            # 400 Bad Request : la demande est refusée par une règle métier.
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                # f-string : {product.quantity} est remplacé par sa valeur dans le texte.
                detail=f"Stock insuffisant : {product.quantity} unité(s) disponible(s)",
            )
        # "-=" : product.quantity = product.quantity - movement_in.quantity
        product.quantity -= movement_in.quantity
    # Entrée de stock : on ajoute simplement les unités.
    else:
        product.quantity += movement_in.quantity

    # Ligne d'historique : tous les champs reçus + l'id de l'utilisateur connecté.
    movement = StockMovement(**movement_in.model_dump(), user_id=current_user.id)
    db.add(movement)
    # Un seul commit = une seule TRANSACTION : la mise à jour du stock ET la ligne d'historique
    # sont enregistrées ensemble, ou pas du tout en cas d'erreur (on dit qu'elle est "atomique").
    db.commit()
    db.refresh(movement)
    return movement


# GET /stock/movements : historique des mouvements, du plus récent au plus ancien.
@router.get("/movements", response_model=list[StockMovementRead])
def list_movements(
    db: SessionDep,
    # Filtre facultatif : ?product_id=3 => seulement les mouvements du produit 3.
    product_id: int | None = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    query = select(StockMovement)
    if product_id is not None:
        query = query.where(StockMovement.product_id == product_id)
    # .desc() = ordre décroissant. L'id sert à départager deux mouvements de la même seconde.
    query = (
        query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .offset(skip)
        .limit(limit)
    )
    return db.scalars(query).all()
