# Tests des routes techniques : /health, /ready et /metrics.
# Ce sont elles que le pipeline de déploiement et la supervision interrogent.

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


def test_health_renvoie_la_version(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    # En test, aucune version n'est fournie : on voit la valeur par défaut "dev".
    assert response.json() == {"status": "ok", "version": "dev"}


def test_ready_quand_la_base_repond(client: TestClient):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_ready_renvoie_503_si_la_base_est_injoignable():
    # On remplace la session par un faux objet dont execute() échoue comme une base arrêtée.
    class SessionEnPanne:
        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))

    app.dependency_overrides[get_db] = lambda: SessionEnPanne()
    try:
        response = TestClient(app).get("/ready")
    finally:
        # Toujours nettoyer, même si le test échoue, pour ne pas perturber les autres tests.
        app.dependency_overrides.clear()
    assert response.status_code == 503


def test_metrics_au_format_prometheus(client: TestClient):
    # Une première requête, pour qu'il y ait quelque chose à compter.
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    # Le compteur de requêtes HTTP de l'instrumentateur est présent, avec la route appelée.
    assert "http_requests_total" in response.text
    assert 'handler="/health"' in response.text
