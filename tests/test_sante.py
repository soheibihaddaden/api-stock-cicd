# Tests des routes techniques (/health).
# Ce sont elles que le pipeline de déploiement et la supervision interrogent.

from fastapi.testclient import TestClient


def test_health_renvoie_la_version(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    # En test, aucune version n'est fournie : on voit la valeur par défaut "dev".
    assert response.json() == {"status": "ok", "version": "dev"}
