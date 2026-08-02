# conftest.py : PyTest le charge automatiquement avant les tests. On y met les FIXTURES
# partagées. Une fixture est une fonction qui PRÉPARE quelque chose pour un test (une base,
# un client HTTP, un utilisateur...). Un test la demande simplement en la nommant en paramètre.
#
# Les tests utilisent un VRAI PostgreSQL (le même moteur qu'en production), mais une base
# SÉPARÉE, "stock_db_test", pour ne jamais toucher aux données de développement.
# Pré-requis : la base tourne dans Docker  ->  docker compose up -d db

# os : accès aux variables d'environnement.
import os
from collections.abc import Generator
from decimal import Decimal

import pytest

# TestClient : envoie de fausses requêtes HTTP à l'application, sans lancer de vrai serveur.
from fastapi.testclient import TestClient

# text : écrire une requête SQL brute ; make_url : découper une URL de connexion en morceaux.
from sqlalchemy import Engine, create_engine, make_url, text

# OperationalError : erreur levée quand la connexion à la base échoue.
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Category, Product, User

# URL de la base de test : variable d'environnement TEST_DATABASE_URL si elle existe,
# sinon cette valeur par défaut (mêmes identifiants que .env.example, base "stock_db_test").
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://stock:stock_password@localhost:5433/stock_db_test",
)


# Crée la base de test dans PostgreSQL si elle n'existe pas encore.
def create_test_database(url: str) -> None:
    # make_url découpe l'URL : url_obj.database vaut "stock_db_test".
    url_obj = make_url(url)
    # On ne peut pas se connecter à une base qui n'existe pas encore : on se connecte donc
    # à la base d'administration "postgres", présente sur tout serveur PostgreSQL.
    # isolation_level="AUTOCOMMIT" : CREATE DATABASE est interdit dans une transaction,
    # on demande donc d'exécuter chaque commande immédiatement, hors transaction.
    admin_engine = create_engine(url_obj.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            # pg_database est le catalogue système qui liste les bases du serveur.
            # :name est un paramètre lié (la valeur est transmise à part, sans risque d'injection).
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url_obj.database},
            )
            # La base n'existe pas : on la crée. (Un nom de base ne peut pas être un paramètre
            # lié, d'où la f-string ; le nom vient de notre propre configuration, pas d'un utilisateur.)
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{url_obj.database}"'))
    # PostgreSQL injoignable : on arrête TOUS les tests avec un message clair.
    except OperationalError:
        pytest.exit(
            "PostgreSQL est injoignable. Lance d'abord la base avec : docker compose up -d db",
            returncode=1,
        )
    finally:
        # finally s'exécute dans tous les cas : on ferme les connexions d'administration.
        admin_engine.dispose()


# scope="session" : cette fixture n'est exécutée qu'UNE fois pour toute la session de tests
# (et non avant chaque test), car créer les tables prend du temps.
@pytest.fixture(scope="session")
def engine() -> Generator[Engine, None, None]:
    create_test_database(TEST_DATABASE_URL)
    test_engine = create_engine(TEST_DATABASE_URL)
    # On supprime puis recrée toutes les tables : on part toujours d'un schéma à jour,
    # même si les modèles ont changé depuis le dernier lancement.
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    # Tout ce qui est avant le yield = préparation ; après le yield = nettoyage.
    yield test_engine
    test_engine.dispose()


# Fixture sans scope => scope "function" : elle est ré-exécutée pour CHAQUE test.
# Technique de la "transaction annulée" : chaque test tourne à l'intérieur d'une grande
# transaction qu'on annule (rollback) à la fin. La base est ainsi vide au début de chaque test,
# et les tests ne peuvent pas s'influencer entre eux.
@pytest.fixture
def db(engine: Engine) -> Generator[Session, None, None]:
    # On ouvre une connexion et on démarre une transaction "extérieure".
    connection = engine.connect()
    transaction = connection.begin()
    # join_transaction_mode="create_savepoint" : quand une route appelle db.commit(),
    # SQLAlchemy valide seulement un SAVEPOINT (un point de sauvegarde) À L'INTÉRIEUR de
    # notre transaction. Pour la route, tout se passe comme d'habitude ; mais rien n'est
    # réellement écrit en base tant que la transaction extérieure n'est pas validée.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    # Le test s'exécute ici avec cette session.
    yield session
    # Nettoyage : on ferme la session, on ANNULE toute la transaction, on rend la connexion.
    session.close()
    transaction.rollback()
    connection.close()


# Client HTTP de test, branché sur la session de test.
@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    # Fonction de remplacement de get_db : elle fournit la session de test.
    def override_get_db() -> Generator[Session, None, None]:
        yield db

    # dependency_overrides : dictionnaire {dépendance d'origine: remplaçante}.
    # Partout où une route demande get_db (directement ou via get_current_user),
    # FastAPI appellera override_get_db à la place.
    app.dependency_overrides[get_db] = override_get_db
    # On n'utilise PAS "with TestClient(app)" : ainsi le lifespan (init_db, qui vise la base
    # de développement) n'est pas exécuté. C'est voulu : les tables de test sont déjà prêtes.
    yield TestClient(app)
    # Après le test : on retire le remplacement pour ne pas affecter d'autres tests.
    app.dependency_overrides.clear()


# Fonction utilitaire (pas une fixture) : insère un utilisateur directement en base.
def create_user(db: Session, email: str, password: str, is_admin: bool = False) -> User:
    user = User(email=email, hashed_password=hash_password(password), is_admin=is_admin)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# Un administrateur prêt à l'emploi. Une fixture peut en utiliser une autre (ici db).
@pytest.fixture
def admin_user(db: Session) -> User:
    return create_user(db, "admin@test.com", "adminpass123", is_admin=True)


# Un utilisateur "normal" (non admin).
@pytest.fixture
def normal_user(db: Session) -> User:
    return create_user(db, "user@test.com", "userpass123")


# En-têtes HTTP d'un admin authentifié. On fabrique directement le token (plus rapide que
# de passer par /auth/login, qui est testé à part dans test_auth.py).
@pytest.fixture
def admin_headers(admin_user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(admin_user.id)}"}


# En-têtes HTTP d'un utilisateur normal authentifié.
@pytest.fixture
def user_headers(normal_user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(normal_user.id)}"}


# Une catégorie existante en base.
@pytest.fixture
def category(db: Session) -> Category:
    category = Category(name="Informatique", description="Matériel informatique")
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


# Un produit existant avec 10 unités en stock et un seuil d'alerte à 3.
@pytest.fixture
def product(db: Session, category: Category) -> Product:
    product = Product(
        sku="CLAV-001",
        name="Clavier mécanique",
        # Decimal("49.90") et non 49.90 (float) : valeur exacte.
        price=Decimal("49.90"),
        quantity=10,
        min_quantity=3,
        category_id=category.id,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product
