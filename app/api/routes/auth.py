from typing import Annotated

# APIRouter : regroupe des routes dans un "mini-application" que l'on branche ensuite sur l'app principale.
from fastapi import APIRouter, Depends, HTTPException, status
# Formulaire standard OAuth2 : champs "username" et "password", envoyés en
# application/x-www-form-urlencoded (un formulaire), et non en JSON.
from fastapi.security import OAuth2PasswordRequestForm
# select : construit une requête SELECT (style SQLAlchemy 2.0).
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.token import Token
from app.schemas.user import UserCreate, UserRead

# prefix="/auth" : toutes les routes de ce fichier commencent par /auth.
# tags : les regroupe sous le titre "Authentification" dans la doc Swagger.
router = APIRouter(prefix="/auth", tags=["Authentification"])


# Décorateur : associe la fonction ci-dessous à la requête POST /auth/register.
# response_model=UserRead : FastAPI convertit la valeur renvoyée en UserRead (et filtre donc
# tout champ non déclaré, comme hashed_password). status_code=201 : "Created".
@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
# user_in: UserCreate => FastAPI lit le corps JSON et le valide avec UserCreate (sinon 422).
# db: SessionDep => FastAPI exécute get_db() et nous passe la session.
def register(user_in: UserCreate, db: SessionDep):
    # SELECT * FROM users WHERE email = :email
    # scalar() renvoie le premier résultat sous forme d'objet User, ou None s'il n'y en a pas.
    # Les valeurs sont envoyées comme PARAMÈTRES (jamais collées dans le SQL) => pas d'injection SQL.
    existing = db.scalar(select(User).where(User.email == user_in.email))
    # Un compte existe déjà avec cet e-mail.
    if existing is not None:
        # raise interrompt la fonction : FastAPI renvoie {"detail": "..."} avec le code 409 Conflict.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Cet e-mail est déjà utilisé"
        )
    # On construit l'objet Python (une future ligne de la table users).
    # is_admin n'est pas fourni => False : impossible de s'inscrire soi-même en tant qu'admin.
    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        # On stocke le hash, jamais le mot de passe en clair.
        hashed_password=hash_password(user_in.password),
    )
    # add : la session commence à "suivre" l'objet. Rien n'est encore écrit en base.
    db.add(user)
    # commit : envoie l'INSERT à PostgreSQL et valide définitivement la transaction.
    db.commit()
    # refresh : relit la ligne en base pour récupérer les valeurs générées par PostgreSQL
    # (id auto-incrémenté, created_at rempli par NOW()).
    db.refresh(user)
    # FastAPI convertit cet objet User en UserRead puis en JSON.
    return user


# POST /auth/login : échange un e-mail + un mot de passe contre un JWT.
@router.post("/login", response_model=Token)
# Depends() SANS argument : FastAPI utilise la classe elle-même comme dépendance et la remplit
# avec les champs du formulaire envoyé.
def login(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: SessionDep):
    # La norme OAuth2 impose le nom "username" : chez nous, il contient l'e-mail.
    user = db.scalar(select(User).where(User.email == form_data.username))
    # Même message que l'e-mail soit inconnu ou le mot de passe faux : un attaquant ne doit pas
    # pouvoir découvrir quels e-mails ont un compte. ("or" s'arrête au 1er True : si user est
    # None, verify_password n'est pas appelé.)
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Bon mot de passe, mais compte désactivé par un administrateur.
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Compte désactivé")
    # On renvoie le token, qui contient l'id de l'utilisateur dans "sub".
    return Token(access_token=create_access_token(user.id))


# GET /auth/me : renvoie le profil de l'utilisateur à qui appartient le token.
@router.get("/me", response_model=UserRead)
# Toute la vérification (token présent, signature valide, non expiré, utilisateur actif)
# est faite par la dépendance get_current_user AVANT que cette fonction ne s'exécute.
def read_me(current_user: CurrentUser):
    return current_user
