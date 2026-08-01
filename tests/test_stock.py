# Tests des mouvements de stock : entrées, sorties, stock insuffisant, historique.

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Product


def test_stock_in_increases_quantity(
    client: TestClient, db: Session, user_headers: dict, product: Product
):
    # Un utilisateur NON admin peut enregistrer un mouvement.
    response = client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "in", "quantity": 5, "reason": "Livraison"},
        headers=user_headers,
    )
    assert response.status_code == 201
    assert response.json()["type"] == "in"
    # refresh : relit le produit en base pour voir la nouvelle quantité.
    db.refresh(product)
    # 10 + 5
    assert product.quantity == 15


def test_stock_out_decreases_quantity(
    client: TestClient, db: Session, user_headers: dict, product: Product
):
    response = client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "out", "quantity": 4, "reason": "Vente"},
        headers=user_headers,
    )
    assert response.status_code == 201
    db.refresh(product)
    # 10 - 4
    assert product.quantity == 6


def test_stock_out_insufficient_returns_400(
    client: TestClient, db: Session, user_headers: dict, product: Product
):
    # On veut sortir 11 unités alors qu'il n'y en a que 10.
    response = client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "out", "quantity": 11},
        headers=user_headers,
    )
    assert response.status_code == 400
    # "in" sur une chaîne : vérifie que le texte contient ce morceau.
    assert "Stock insuffisant" in response.json()["detail"]
    db.refresh(product)
    # Rien n'a changé.
    assert product.quantity == 10


def test_movement_with_zero_quantity_returns_422(
    client: TestClient, user_headers: dict, product: Product
):
    response = client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "in", "quantity": 0},
        headers=user_headers,
    )
    assert response.status_code == 422


def test_movement_with_invalid_type_returns_422(
    client: TestClient, user_headers: dict, product: Product
):
    # "transfert" ne fait pas partie de l'enum MovementType.
    response = client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "transfert", "quantity": 1},
        headers=user_headers,
    )
    assert response.status_code == 422


def test_movement_on_unknown_product_returns_404(client: TestClient, user_headers: dict):
    response = client.post(
        "/stock/movements",
        json={"product_id": 99999, "type": "in", "quantity": 1},
        headers=user_headers,
    )
    assert response.status_code == 404


def test_movement_requires_authentication(client: TestClient, product: Product):
    response = client.post(
        "/stock/movements", json={"product_id": product.id, "type": "in", "quantity": 1}
    )
    assert response.status_code == 401


def test_list_movements_filtered_by_product(
    client: TestClient, user_headers: dict, product: Product
):
    # Deux mouvements sur le produit : une entrée puis une sortie.
    client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "in", "quantity": 3},
        headers=user_headers,
    )
    client.post(
        "/stock/movements",
        json={"product_id": product.id, "type": "out", "quantity": 2},
        headers=user_headers,
    )

    response = client.get(
        "/stock/movements", params={"product_id": product.id}, headers=user_headers
    )
    assert response.status_code == 200
    # Du plus récent au plus ancien : la sortie d'abord, puis l'entrée.
    assert [m["type"] for m in response.json()] == ["out", "in"]
