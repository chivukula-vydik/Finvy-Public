import secrets
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from main import app
    return TestClient(app)


@pytest.fixture
def user(client):
    from api.security import _otp_store
    email = f"sec_{secrets.token_hex(4)}@test.com"
    client.post("/api/auth/send-otp", json={"email": email})
    otp = _otp_store[email]["otp"]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    client.post("/api/auth/set-password", json={"email": email, "password": "Test1234!"})
    token = client.post("/api/login", json={"email": email, "password": "Test1234!"}).json()["token"]
    return email, token


@pytest.mark.parametrize("raw", ["9876543210", "+919876543210", "91 98765 43210",
                                 "09876543210", "+91-98765-43210"])
def test_phone_numbers_starting_with_9_are_kept(raw):
    from api.security import _normalize_in_phone
    assert _normalize_in_phone(raw) == "9876543210"


@pytest.mark.parametrize("raw", ["12345", "1234567890", "98765432101234"])
def test_invalid_phone_rejected(raw):
    from api.security import _normalize_in_phone
    with pytest.raises(HTTPException):
        _normalize_in_phone(raw)


def test_send_otp_cooldown_and_cap(client):
    from api.security import _otp_send_log
    email = f"rl_{secrets.token_hex(4)}@test.com"
    assert client.post("/api/auth/send-otp", json={"email": email}).status_code == 200
    assert client.post("/api/auth/send-otp", json={"email": email}).status_code == 429

    key = f"email:{email}"
    old = datetime.now(timezone.utc) - timedelta(minutes=5)
    _otp_send_log[key] = [old] * 5
    assert client.post("/api/auth/send-otp", json={"email": email}).status_code == 429


def test_resending_does_not_reset_guess_budget(client):
    from api.security import _otp_store, _otp_send_log
    email = f"bf_{secrets.token_hex(4)}@test.com"
    blocked = False
    for _ in range(5):
        _otp_send_log.pop(f"email:{email}", None)  # isolate the failure cap
        if client.post("/api/auth/send-otp", json={"email": email}).status_code == 429:
            blocked = True
            break
        real = _otp_store[email]["otp"]
        wrong = "000000" if real != "000000" else "111111"
        for _ in range(3):
            client.post("/api/auth/verify-otp", json={"email": email, "otp": wrong})
    assert blocked, "10 wrong guesses across resends should block new codes"


def test_register_endpoint_removed(client):
    res = client.post("/api/register", json={"email": "x@y.com", "password": "pw"})
    assert res.status_code in (404, 405)


def test_login_rejects_missing_fields(client):
    assert client.post("/api/login", json={"email": "x@y.com"}).status_code == 422


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/rlhf", {"ticker": "TCS.NS", "user_feedback": "TOO_HIGH"}),
    ("post", "/api/rag/ingest/TCS.NS", None),
    ("get",  "/api/rag/status/TCS.NS", None),
    ("post", "/api/rag/chat/TCS.NS", {"query": "hi"}),
])
def test_cost_endpoints_need_auth(client, method, path, body):
    res = getattr(client, method)(path, json=body) if body else getattr(client, method)(path)
    assert res.status_code == 401


def test_rlhf_weight_is_server_side(client, user, monkeypatch):
    import requests
    sent = {}
    monkeypatch.setattr(requests, "post", lambda url, json, timeout: sent.update(json))
    _, token = user
    res = client.post("/api/rlhf", headers={"Authorization": f"Bearer {token}"},
                      json={"ticker": "TCS.NS", "user_feedback": "TOO_LOW",
                            "error_pct": 10, "weighted_reward": 999})
    assert res.status_code == 200
    assert sent["direction"] == 1
    assert sent["weighted_reward"] == 0.9


def test_rlhf_fair_is_accepted(client, user, monkeypatch):
    import requests
    sent = {}
    monkeypatch.setattr(requests, "post", lambda url, json, timeout: sent.update(json))
    _, token = user
    res = client.post("/api/rlhf", headers={"Authorization": f"Bearer {token}"},
                      json={"ticker": "TCS.NS", "user_feedback": "FAIR"})
    assert res.status_code == 200 and sent["direction"] == 0


def test_idle_session_expires(client, user):
    import hashlib
    from api.db import SessionLocal, SessionModel
    from api.security import SESSION_IDLE_TTL
    _, token = user
    db = SessionLocal()
    s = db.query(SessionModel).filter(
        SessionModel.token_hash == hashlib.sha256(token.encode()).hexdigest()).first()
    s.last_active_at = datetime.now(timezone.utc) - SESSION_IDLE_TTL - timedelta(minutes=1)
    db.commit()
    db.close()
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_manual_trade_rejects_nonpositive_price(client, user):
    email, token = user
    h = {"Authorization": f"Bearer {token}"}
    assert client.post(f"/api/portfolio/{email}/add", headers=h,
                       json={"ticker": "TCS.NS", "qty": 1, "buy_price": 0}).status_code == 400
    client.post(f"/api/portfolio/{email}/add", headers=h,
                json={"ticker": "TCS.NS", "qty": 1, "buy_price": 100})
    assert client.post(f"/api/portfolio/{email}/sell", headers=h,
                       json={"ticker": "TCS.NS", "qty": 1, "sell_price": -5}).status_code == 400


def test_mark_phone_verified_requires_real_otp(client, user):
    from api.security import _phone_otp_store
    email, token = user
    h = {"Authorization": f"Bearer {token}"}
    body = {"email": email, "phone": "+919876500001"}
    assert client.post("/api/auth/profile/verify-phone", headers=h, json=body).status_code == 403

    client.post("/api/auth/send-phone-otp", json={"phone": "9876500001"})
    otp = _phone_otp_store["9876500001"]["otp"]
    res = client.post("/api/auth/verify-phone-otp", json={"phone": "9876500001", "otp": otp})
    assert res.json()["phone"] == "+919876500001"
    assert client.post("/api/auth/profile/verify-phone", headers=h, json=body).status_code == 200
    # one-shot: the same verification can't be replayed
    assert client.post("/api/auth/profile/verify-phone", headers=h, json=body).status_code == 403


def test_login_locks_after_repeated_failures(client, user):
    from api.security import _login_fail_log
    email, _ = user
    _login_fail_log.clear()
    codes = [client.post("/api/login", json={"email": email, "password": "wrong-pass"}).status_code
             for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    # correct password is also refused while locked
    assert client.post("/api/login", json={"email": email, "password": "Test1234!"}).status_code == 429
    _login_fail_log.clear()
    assert client.post("/api/login", json={"email": email, "password": "Test1234!"}).status_code == 200


def test_legacy_plaintext_passwords_are_hashed_and_never_compared():
    from api.db import SessionLocal, User
    from api.security import _hash_legacy_passwords, _verify_password
    db = SessionLocal()
    email = f"legacy_{secrets.token_hex(4)}@test.com"
    db.add(User(email=email, password="plain-old-pw"))
    db.commit()
    db.close()
    _hash_legacy_passwords()
    db = SessionLocal()
    u = db.query(User).filter(User.email == email).first()
    assert u.password.startswith("pbkdf2_sha256$")
    assert _verify_password("plain-old-pw", u.password)
    db.close()
    assert not _verify_password("plain-old-pw", "plain-old-pw")
