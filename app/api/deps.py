# Dépendances partagées par les routes.
# Une DÉPENDANCE est une fonction que FastAPI exécute AVANT la route ; son résultat est passé
# en paramètre à la route. C'est l'"injection de dépendances" : la route déclare ce dont
# elle a besoin (une session, l'utilisateur connecté...) et FastAPI le lui fournit.

# Annotated[Type, info] : un type accompagné d'informations en plus (ici : Depends).
from typing import Annotated

import jwt

# Depends : déclare une dépendance. HTTPException : interrompt la requête avec un code d'erreur.
# status : constantes lisibles pour les codes HTTP (status.HTTP_401_UNAUTHORIZED = 401).
from fastapi import Depends, HTTPException, status

# OAuth2PasswordBearer : sait lire le token dans l'en-tête "Authorization: Bearer <token>".
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User

# Objet "schéma de sécurité". Utilisé comme dépendance, il renvoie le token (une chaîne).
# Si l'en-tête Authorization est absent, il répond lui-même 401 sans exécuter la route.
# tokenUrl : URL où l'on obtient un token ; Swagger l'utilise pour son bouton "Authorize".
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# Alias réutilisables. Dans une route, écrire "db: SessionDep" revient à écrire
# "db: Annotated[Session, Depends(get_db)]" : "donne-moi une session de base de données".
SessionDep = Annotated[Session, Depends(get_db)]
# "token: TokenDep" = "donne-moi le token extrait de l'en-tête Authorization".
TokenDep = Annotated[str, Depends(oauth2_scheme)]


# Dépendance qui renvoie l'utilisateur connecté à partir du token.
# Elle dépend elle-même de deux dépendances (db et token) : FastAPI résout toute la chaîne.
def get_current_user(db: SessionDep, token: TokenDep) -> User:
    # Erreur préparée à l'avance. Même message quelle que soit la cause exacte :
    # on ne donne aucun indice à un éventuel attaquant.
    credentials_exception = HTTPException(
        # 401 Unauthorized = "je ne sais pas qui tu es".
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Identifiants invalides ou token expiré",
        # La norme HTTP demande cet en-tête dans une réponse 401 avec authentification Bearer.
        headers={"WWW-Authenticate": "Bearer"},
    )
    # try/except : on "essaie" le bloc ; si une des exceptions listées survient, on va dans except.
    try:
        # Vérifie la signature + l'expiration et renvoie le payload (dict).
        payload = decode_access_token(token)
        # "sub" contient l'id de l'utilisateur en texte : on le reconvertit en entier.
        user_id = int(payload["sub"])
    # jwt.InvalidTokenError : token falsifié, mal formé ou expiré ;
    # KeyError : pas de clé "sub" dans le payload ; ValueError : "sub" n'est pas un nombre.
    except (jwt.InvalidTokenError, KeyError, ValueError):
        # "from None" : on remplace volontairement l'erreur technique par une réponse 401 propre,
        # sans afficher l'erreur d'origine dans les logs comme si c'était un bug.
        raise credentials_exception from None
    # db.get(Modèle, clé_primaire) : SELECT ... WHERE id = :id. Renvoie None si introuvable.
    user = db.get(User, user_id)
    # Utilisateur supprimé ou désactivé depuis la création du token => refusé.
    if user is None or not user.is_active:
        raise credentials_exception
    # Tout est bon : la route reçoit l'objet User.
    return user


# Alias : une route qui déclare "current_user: CurrentUser" exige d'être connecté.
CurrentUser = Annotated[User, Depends(get_current_user)]


# Dépendance construite SUR une autre : il faut d'abord être connecté, puis être admin.
def get_current_admin(current_user: CurrentUser) -> User:
    if not current_user.is_admin:
        # 403 Forbidden = "je sais qui tu es, mais tu n'as pas le droit".
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Droits administrateur requis",
        )
    return current_user


# Alias : "admin: CurrentAdmin" exige un administrateur connecté.
CurrentAdmin = Annotated[User, Depends(get_current_admin)]
