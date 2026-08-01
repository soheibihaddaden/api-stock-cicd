from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, get_current_admin, get_current_user
from app.models import Category
from app.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate

# dependencies=[...] au niveau du ROUTEUR : get_current_user s'exécute avant CHAQUE route
# de ce fichier => il faut être connecté pour toucher aux catégories (sinon 401).
router = APIRouter(
    prefix="/categories",
    tags=["Catégories"],
    dependencies=[Depends(get_current_user)],
)


# Fonction utilitaire (ce n'est PAS une route : pas de décorateur).
# Récupère une catégorie par son id ou interrompt la requête avec une erreur 404.
# Elle est aussi réutilisée par le fichier products.py.
def get_category_or_404(db: Session, category_id: int) -> Category:
    # SELECT ... FROM categories WHERE id = :category_id
    category = db.get(Category, category_id)
    if category is None:
        # 404 Not Found : la ressource demandée n'existe pas.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catégorie introuvable")
    return category


# GET /categories : liste de toutes les catégories, triées par nom.
# Chemin "" (vide) : l'URL est exactement le préfixe, /categories.
# list[CategoryRead] : la réponse est un tableau JSON d'objets CategoryRead.
@router.get("", response_model=list[CategoryRead])
def list_categories(db: SessionDep):
    # select(Category).order_by(Category.name) => SELECT * FROM categories ORDER BY name
    # scalars() renvoie directement des objets Category ; all() les rassemble dans une liste.
    return db.scalars(select(Category).order_by(Category.name)).all()


# POST /categories : création (réservée aux administrateurs).
# dependencies=[Depends(get_current_admin)] au niveau de la ROUTE : on exige un admin,
# sans avoir besoin de récupérer l'objet utilisateur dans la fonction (sinon 403).
@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin)],
)
def create_category(category_in: CategoryCreate, db: SessionDep):
    # Le nom doit être unique : on vérifie avant d'insérer, pour renvoyer une erreur claire.
    if db.scalar(select(Category).where(Category.name == category_in.name)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette catégorie existe déjà")
    # model_dump() transforme le schéma Pydantic en dict : {"name": ..., "description": ...}.
    # ** "déplie" ce dict en arguments nommés : Category(name=..., description=...).
    category = Category(**category_in.model_dump())
    db.add(category)
    db.commit()
    # Récupère l'id généré par PostgreSQL.
    db.refresh(category)
    return category


# GET /categories/{category_id} : une seule catégorie.
# {category_id} dans le chemin devient le paramètre category_id de la fonction.
# Grâce à l'annotation "int", FastAPI convertit "3" en 3 et répond 422 si ce n'est pas un nombre.
@router.get("/{category_id}", response_model=CategoryRead)
def read_category(category_id: int, db: SessionDep):
    return get_category_or_404(db, category_id)


# PATCH /categories/{category_id} : modification partielle (admin).
@router.patch(
    "/{category_id}",
    response_model=CategoryRead,
    dependencies=[Depends(get_current_admin)],
)
def update_category(category_id: int, category_in: CategoryUpdate, db: SessionDep):
    category = get_category_or_404(db, category_id)
    # exclude_unset=True : ne garder QUE les champs réellement envoyés par le client.
    # Ainsi, un champ absent du JSON n'écrase pas la valeur existante.
    update_data = category_in.model_dump(exclude_unset=True)
    # Si on renomme, le nouveau nom ne doit pas déjà appartenir à une AUTRE catégorie.
    if "name" in update_data and update_data["name"] != category.name:
        if db.scalar(select(Category).where(Category.name == update_data["name"])) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette catégorie existe déjà")
    # .items() donne les paires (clé, valeur) du dict, ex. ("name", "Bureautique").
    for field, value in update_data.items():
        # setattr(objet, "name", valeur) équivaut à : objet.name = valeur
        setattr(category, field, value)
    # SQLAlchemy a détecté les attributs modifiés : commit() envoie l'UPDATE correspondant.
    db.commit()
    db.refresh(category)
    return category


# DELETE /categories/{category_id} : suppression (admin).
# 204 No Content : succès, mais la réponse n'a pas de corps.
@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_category(category_id: int, db: SessionDep) -> None:
    category = get_category_or_404(db, category_id)
    # category.products déclenche un SELECT des produits liés (grâce à relationship).
    # Une liste vide est "fausse" en Python : le if n'est vrai que s'il reste des produits.
    if category.products:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Impossible de supprimer une catégorie qui contient des produits",
        )
    # Marque l'objet pour suppression ; commit() envoie le DELETE.
    db.delete(category)
    db.commit()
