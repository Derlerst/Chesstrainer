import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import fixture_text


@pytest.fixture
def client():
    return TestClient(app)


def _register(client):
    r = client.post("/api/auth/register", json={"email": "alex@example.com", "password": "bardzo-tajne-haslo"})
    assert r.status_code == 201, r.text
    return r


def test_auth_flow_and_closed_registration(client):
    assert client.get("/api/auth/status").json() == {"has_users": False, "registration_open": True}
    assert client.get("/api/games").status_code == 401
    _register(client)
    assert client.get("/api/auth/me").json()["email"] == "alex@example.com"
    other = TestClient(app)
    r = other.post("/api/auth/register", json={"email": "x@example.com", "password": "inne-haslo-123"})
    assert r.status_code == 403
    assert other.post("/api/auth/login", json={"email": "alex@example.com", "password": "zle-haslo"}).status_code == 401
    assert (
        other.post("/api/auth/login", json={"email": "alex@example.com", "password": "bardzo-tajne-haslo"}).status_code
        == 200
    )
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_import_list_detail_dashboard(client):
    _register(client)
    files = [("files", ("mixed.pgn", fixture_text("mixed.pgn"), "application/x-chess-pgn"))]
    r = client.post("/api/imports", files=files, data={"my_name": "Derlesrt"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["total"], body["inserted"], body["invalid"]) == (4, 2, 2)
    again = client.post("/api/imports", data={"text": fixture_text("scholar.pgn")}).json()
    assert (again["inserted"], again["duplicates"]) == (0, 1)

    page = client.get("/api/games", params={"result": "win"}).json()
    assert page["total"] == 1
    item = page["items"][0]
    assert item["user_color"] == "white" and item["analysis_status"] == "queued"

    detail = client.get(f"/api/games/{item['id']}").json()
    assert len(detail["moves"]) == 7 and detail["moves"][6]["san"] == "Qxf7#"
    assert client.post(f"/api/games/{item['id']}/analyze").json()["status"] == "queued"

    dash = client.get("/api/stats/dashboard").json()
    assert dash["total_games"] == 2
    assert dash["results"]["all"]["games"] == 1  # druga partia nie ma Twojego koloru
    assert dash["target_rating"] == 1800
    assert client.get("/api/games/-/queue").json()["queued"] == 1
