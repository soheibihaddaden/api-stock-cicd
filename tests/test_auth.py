# Tests de l'authentification : inscription, connexion, routes protégées.
# Chaque fonction dont le nom commence par "test_" est un test. Ses paramètres (client, db...)
# sont des fixtures : PyTest les prépare (voir conftest.py) et les passe automatiquement.
# "assert condition" : si la condition est fausse, le test échoue et PyTest affiche les valeurs.

from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.models import User


def test_register_creates_user(client: TestClient):
    # json=... : envoie ce dict en corps JSON de la requête.
    response = client.post(
        "/auth/register",
        json={"email": "alice@test.com", "password": "motdepasse123", "full_name": "Alice"},
    )
    # 201 = ressource créée.
    assert response.status_code == 201
    # .json() transforme le corps de la réponse en dict Python.
    data = response.json()
    assert data["email"] == "alice@test.com"
    # Une inscription ne donne jamais les droits admin.
    assert data["is_admin"] is False
    # Le mot de passe et son hash ne doivent JAMAIS apparaître dans la réponse.
    assert "password" not in data
    assert "hashed_password" not in data


def test_register_duplicate_email_returns_409(client: TestClient, normal_user: User):
    # normal_user (fixture) a déjà l'e-mail user@test.com.
    response = client.post(
        "/auth/register", json={"email": "user@test.com", "password": "motdepasse123"}
    )
    assert response.status_code == 409


def test_register_invalid_data_returns_422(client: TestClient):
    # E-mail invalide ET mot de passe trop court : Pydantic refuse, FastAPI répond 422.
    response = client.post("/auth/register", json={"email": "pas-un-email", "password": "court"})
    assert response.status_code == 422


def test_login_then_access_me(client: TestClient, normal_user: User):
    # data=... (et non json=...) : envoi en FORMULAIRE, comme l'exige la norme OAuth2.
    response = client.post(
        "/auth/login", data={"username": "user@test.com", "password": "userpass123"}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["token_type"] == "bearer"

    # On utilise le token obtenu pour appeler une route protégée.
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "user@test.com"


def test_login_wrong_password_returns_401(client: TestClient, normal_user: User):
    response = client.post(
        "/auth/login", data={"username": "user@test.com", "password": "mauvais-mdp"}
    )
    assert response.status_code == 401


def test_login_unknown_email_returns_401(client: TestClient):
    response = client.post(
        "/auth/login", data={"username": "inconnu@test.com", "password": "peu-importe"}
    )
    # Même code que pour un mauvais mot de passe : on ne révèle pas si l'e-mail existe.
    assert response.status_code == 401


def test_me_without_token_returns_401(client: TestClient):
    # Aucun en-tête Authorization : OAuth2PasswordBearer refuse avant même la route.
    assert client.get("/auth/me").status_code == 401


def test_me_with_invalid_token_returns_401(client: TestClient):
    response = client.get("/auth/me", headers={"Authorization": "Bearer ceci.nest.pasuntoken"})
    assert response.status_code == 401


def test_me_with_expired_token_returns_401(client: TestClient, normal_user: User):
    # Durée négative => token déjà expiré au moment de sa création.
    expired = create_access_token(normal_user.id, expires_delta=timedelta(minutes=-1))
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
