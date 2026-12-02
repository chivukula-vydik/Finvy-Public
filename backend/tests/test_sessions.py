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
    """Create a user + session via OTP flow, return (email, token)."""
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


def test_auth_me_valid_token(client, seeded_user):
    email, token = seeded_user
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["email"] == email


def test_auth_me_no_token(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401


def test_auth_me_invalid_token(client):
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer bogus-token-12345"})
    assert res.status_code == 401


def test_list_sessions(client, seeded_user):
    email, token = seeded_user
    res = client.get("/api/auth/sessions", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    sessions = res.json()
    assert len(sessions) >= 1
    assert any(s["is_current"] for s in sessions)


def test_revoke_other_session(client, seeded_user):
    email, token = seeded_user
    # Login again to create a second session
    from api.security import _otp_store, _otp_send_log
    _otp_send_log.clear()  # skip the 30 s resend cooldown
    client.post("/api/auth/send-otp", json={"email": email})
    otp = _otp_store[email]["otp"]
    res2 = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    token2 = res2.json()["token"]

    # List sessions from first token — should see 2
    sessions = client.get("/api/auth/sessions", headers={"Authorization": f"Bearer {token}"}).json()
    assert len(sessions) == 2

    # Revoke the second session from the first
    other_id = [s for s in sessions if not s["is_current"]][0]["id"]
    res = client.delete(f"/api/auth/sessions/{other_id}", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200

    # Second token should now be invalid
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"})
    assert res.status_code == 401


def test_revoke_others(client, seeded_user):
    email, token = seeded_user
    # Create second session
    from api.security import _otp_store, _otp_send_log
    _otp_send_log.clear()  # skip the 30 s resend cooldown
    client.post("/api/auth/send-otp", json={"email": email})
    otp = _otp_store[email]["otp"]
    res2 = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    token2 = res2.json()["token"]

    # Revoke all others from first
    res = client.post("/api/auth/sessions/revoke-others", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200

    # Original token still works
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    # Second token revoked
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 401


def test_logout(client, seeded_user):
    email, token = seeded_user
    res = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    # Token no longer valid
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
