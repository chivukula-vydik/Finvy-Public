import secrets
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from main import app
    return TestClient(app)


@pytest.fixture
def seeded_user(client):
    email = f"test_{secrets.token_hex(4)}@test.com"
    client.post("/api/auth/send-otp", json={"email": email})
    from api.security import _otp_store
    otp = _otp_store[email]["otp"]
    res = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    data = res.json()
    token = data.get("token")
    if not token:
        client.post("/api/auth/set-password", json={"email": email, "password": "Test1234!"})
        res2 = client.post("/api/login", json={"email": email, "password": "Test1234!"})
        token = res2.json()["token"]
    return email, token


def test_get_settings_defaults(client, seeded_user):
    _, token = seeded_user
    res = client.get("/api/settings", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    d = res.json()
    assert d["language"] == "en"
    assert d["theme"] == "dark"
    assert d["currency_format"] == "INR"
    assert d["number_format"] == "Indian"


def test_update_settings(client, seeded_user):
    _, token = seeded_user
    res = client.put("/api/settings", json={"language": "hi", "theme": "light"},
                     headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    # Verify persisted
    res2 = client.get("/api/settings", headers={"Authorization": f"Bearer {token}"})
    d = res2.json()
    assert d["language"] == "hi"
    assert d["theme"] == "light"
    assert d["currency_format"] == "INR"  # unchanged


def test_update_settings_no_auth(client):
    res = client.put("/api/settings", json={"language": "hi"})
    assert res.status_code == 401
