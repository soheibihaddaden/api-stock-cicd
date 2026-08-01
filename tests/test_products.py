# Tests des produits : CRUD, recherche, pagination, alerte de stock bas.

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Product, StockMovement


def test_create_product_with_initial_stock(
    client: TestClient, db: Session, admin_headers: dict, category: Category
):
    payload = {
        "sku": "SOUR-001",
        "name": "Souris sans fil",
        "price": "19.99",
        "quantity": 25,
        "min_quantity": 5,
        "category_id": category.id,
    }
    response = client.post("/products", json=payload, headers=admin_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["quantity"] == 25
    # Pydantic renvoie les Decimal sous forme de texte pour ne perdre aucune précision.
    assert data["price"] == "19.99"

    # Le stock initial doit avoir été tracé par un mouvement d'entrée.
    # On interroge directement la base pour le vérifier.
    movements = db.scalars(
        select(StockMovement).where(StockMovement.product_id == data["id"])
    ).all()
    # len() : nombre d'éléments de la liste.
    assert len(movements) == 1
    assert movements[0].quantity == 25
    assert movements[0].reason == "Stock initial"


def test_normal_user_cannot_create_product(client: TestClient, user_headers: dict):
    payload = {"sku": "X-1", "name": "Produit", "price": "1.00"}
    assert client.post("/products", json=payload, headers=user_headers).status_code == 403


def test_duplicate_sku_returns_409(client: TestClient, admin_headers: dict, product: Product):
    # La fixture product a déjà le SKU "CLAV-001".
    payload = {"sku": "CLAV-001", "name": "Autre clavier", "price": "10.00"}
    assert client.post("/products", json=payload, headers=admin_headers).status_code == 409


def test_create_product_with_unknown_category_returns_404(client: TestClient, admin_headers: dict):
    payload = {"sku": "X-1", "name": "Produit", "price": "1.00", "category_id": 99999}
    assert client.post("/products", json=payload, headers=admin_headers).status_code == 404


def test_create_product_with_negative_price_returns_422(client: TestClient, admin_headers: dict):
    payload = {"sku": "X-1", "name": "Produit", "price": "-5.00"}
    assert client.post("/products", json=payload, headers=admin_headers).status_code == 422


def test_list_products_with_search_and_pagination(
    client: TestClient, db: Session, user_headers: dict, product: Product
):
    # On ajoute un 2e produit directement en base.
    db.add(Product(sku="ECR-001", name="Écran 27 pouces", price=Decimal("199.00"), quantity=4))
    db.commit()

    # Sans filtre : les deux produits.
    assert len(client.get("/products", headers=user_headers).json()) == 2

    # params=... : ajoute ?search=clavier à l'URL. Recherche insensible à la casse.
    found = client.get("/products", params={"search": "CLAVIER"}, headers=user_headers).json()
    assert [p["sku"] for p in found] == ["CLAV-001"]

    # Pagination : 1 seul élément, en sautant le premier => c'est le 2e produit.
    page = client.get("/products", params={"skip": 1, "limit": 1}, headers=user_headers).json()
    assert [p["sku"] for p in page] == ["ECR-001"]


def test_low_stock_endpoint(client: TestClient, db: Session, user_headers: dict, product: Product):
    # product : 10 en stock, seuil 3 => pas en alerte. On ajoute un produit à 2 pour un seuil de 5.
    db.add(Product(sku="CABLE-01", name="Câble HDMI", price=Decimal("9.90"), quantity=2, min_quantity=5))
    db.commit()

    response = client.get("/products/low-stock", headers=user_headers)
    assert response.status_code == 200
    assert [p["sku"] for p in response.json()] == ["CABLE-01"]


def test_patch_product_ignores_quantity(client: TestClient, admin_headers: dict, product: Product):
    # On tente aussi de modifier la quantité : ce champ n'existe pas dans ProductUpdate, il est ignoré.
    response = client.patch(
        f"/products/{product.id}",
        json={"price": "39.90", "quantity": 999},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["price"] == "39.90"
    # La quantité n'a pas bougé : elle ne change que via les mouvements de stock.
    assert response.json()["quantity"] == 10


def test_read_unknown_product_returns_404(client: TestClient, user_headers: dict):
    assert client.get("/products/99999", headers=user_headers).status_code == 404


def test_delete_product(client: TestClient, admin_headers: dict, product: Product):
    assert client.delete(f"/products/{product.id}", headers=admin_headers).status_code == 204
    assert client.get(f"/products/{product.id}", headers=admin_headers).status_code == 404
