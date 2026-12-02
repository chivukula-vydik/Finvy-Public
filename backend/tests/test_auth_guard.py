"""Ownership and password-handling checks for the auth layer."""
import secrets
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from main import app
    return TestClient(app)


def _signup(client):
    from api.security import _otp_store
    email = f"guard_{secrets.token_hex(4)}@test.com"
    client.post("/api/auth/send-otp", json={"email": email})
    otp = _otp_store[email]["otp"]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    assert client.post("/api/auth/set-password", json={"email": email, "password": "Test1234!"}).status_code == 200
    token = client.post("/api/login", json={"email": email, "password": "Test1234!"}).json()["token"]
    return email, {"Authorization": f"Bearer {token}"}


def test_email_routes_require_matching_session(client):
    alice, alice_h = _signup(client)
    bob, _ = _signup(client)
    assert client.get(f"/api/portfolio/{alice}").status_code == 401
    assert client.get(f"/api/portfolio/{bob}", headers=alice_h).status_code == 403
    assert client.get(f"/api/wallet/{bob}", headers=alice_h).status_code == 403
    assert client.get(f"/api/portfolio/{alice}", headers=alice_h).status_code == 200


def test_set_password_needs_otp_or_session(client):
    victim, _ = _signup(client)
    res = client.post("/api/auth/set-password", json={"email": victim, "password": "hijacked123"})
    assert res.status_code == 403
    assert client.post("/api/login", json={"email": victim, "password": "Test1234!"}).status_code == 200


def test_passwords_are_hashed_and_legacy_rows_upgrade(client):
    from api.db import SessionLocal, User
    email, _ = _signup(client)
    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    assert user.password.startswith("pbkdf2_sha256$")
    user.password = "legacyPlain1"  # simulate a row written before hashing existed
    db.commit()
    # plaintext is never compared directly ...
    assert client.post("/api/login", json={"email": email, "password": "legacyPlain1"}).status_code == 401
    # ... it is hashed by the startup migration, after which login works
    from api.security import _hash_legacy_passwords, _login_fail_log
    _hash_legacy_passwords()
    _login_fail_log.clear()
    db.refresh(user)
    assert user.password.startswith("pbkdf2_sha256$")
    assert client.post("/api/login", json={"email": email, "password": "legacyPlain1"}).status_code == 200
    db.close()


def test_otp_locks_after_too_many_attempts(client):
    from api.security import _otp_store
    email = f"brute_{secrets.token_hex(4)}@test.com"
    client.post("/api/auth/send-otp", json={"email": email})
    for _ in range(5):
        client.post("/api/auth/verify-otp", json={"email": email, "otp": "000000"})
    assert email not in _otp_store
