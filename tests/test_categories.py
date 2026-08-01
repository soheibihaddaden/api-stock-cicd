# Tests des catégories : droits d'accès (connecté / admin) et règles métier.

from fastapi.testclient import TestClient

from app.models import Category, Product


def test_list_categories_requires_authentication(client: TestClient):
    # Pas de token => 401.
    assert client.get("/categories").status_code == 401


def test_admin_can_create_category(client: TestClient, admin_headers: dict):
    response = client.post(
        "/categories",
        json={"name": "Bureautique", "description": "Papeterie"},
        headers=admin_headers,
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Bureautique"
    # L'id a bien été généré par PostgreSQL.
    assert isinstance(response.json()["id"], int)


def test_normal_user_cannot_create_category(client: TestClient, user_headers: dict):
    response = client.post("/categories", json={"name": "Bureautique"}, headers=user_headers)
    # Connecté mais pas admin => 403.
    assert response.status_code == 403


def test_duplicate_category_returns_409(
    client: TestClient, admin_headers: dict, category: Category
):
    # La fixture category s'appelle déjà "Informatique".
    response = client.post("/categories", json={"name": "Informatique"}, headers=admin_headers)
    assert response.status_code == 409


def test_list_and_read_category(client: TestClient, user_headers: dict, category: Category):
    # Un utilisateur normal peut LIRE les catégories.
    listing = client.get("/categories", headers=user_headers)
    assert listing.status_code == 200
    # Compréhension de liste : on extrait le nom de chaque catégorie renvoyée.
    assert [c["name"] for c in listing.json()] == ["Informatique"]

    detail = client.get(f"/categories/{category.id}", headers=user_headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == category.id


def test_read_unknown_category_returns_404(client: TestClient, user_headers: dict):
    assert client.get("/categories/99999", headers=user_headers).status_code == 404


def test_patch_category_updates_only_sent_fields(
    client: TestClient, admin_headers: dict, category: Category
):
    # On n'envoie QUE la description : le nom doit rester inchangé (exclude_unset).
    response = client.patch(
        f"/categories/{category.id}",
        json={"description": "Nouvelle description"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["description"] == "Nouvelle description"
    assert response.json()["name"] == "Informatique"


def test_patch_category_with_null_name_returns_422(
    client: TestClient, admin_headers: dict, category: Category
):
    # Le validateur name_not_null refuse un null explicite.
    response = client.patch(
        f"/categories/{category.id}", json={"name": None}, headers=admin_headers
    )
    assert response.status_code == 422


def test_delete_empty_category(client: TestClient, admin_headers: dict, category: Category):
    response = client.delete(f"/categories/{category.id}", headers=admin_headers)
    # 204 : succès sans contenu.
    assert response.status_code == 204
    # Elle n'existe plus.
    assert client.get(f"/categories/{category.id}", headers=admin_headers).status_code == 404


def test_cannot_delete_category_with_products(
    client: TestClient, admin_headers: dict, category: Category, product: Product
):
    # La fixture product est rangée dans la fixture category.
    response = client.delete(f"/categories/{category.id}", headers=admin_headers)
    assert response.status_code == 409
