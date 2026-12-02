import hashlib
import hmac
import os
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests as req_lib
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from api.config import (
    _STATE_SECRET,
    FAST2SMS_KEY,
    SMTP_HOST,
    SMTP_PASS,
    SMTP_PORT,
    SMTP_USER,
)
from api.db import SessionLocal, SessionModel, User, UserSettings, get_db


def _make_state() -> str:
    nonce = secrets.token_urlsafe(16)
    ts    = str(int(time.time()))
    sig   = hmac.new(_STATE_SECRET.encode(), f"{nonce}:{ts}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{nonce}.{ts}.{sig}"


def _verify_state(state: str) -> bool:
    try:
        nonce, ts, sig = state.split(".")
        if int(time.time()) - int(ts) > 600:
            return False
        expected = hmac.new(_STATE_SECRET.encode(), f"{nonce}:{ts}".encode(), hashlib.sha256).hexdigest()[:24]
        return hmac.compare_digest(expected, sig)
    except Exception:
        return False

_otp_store:       dict = {}
_phone_otp_store: dict = {}
_otp_verified:    dict = {}  # email -> expiry; lets set-password run once after a verified OTP
_phone_verified:  dict = {}  # 10-digit phone -> expiry; lets profile/verify-phone run once

# Rate limits are per email / phone and survive re-sending a code, so the
# per-code attempt cap can't be reset by requesting a new one.
_OTP_SEND_LIMIT   = 5     # codes per key per window
_OTP_FAIL_LIMIT   = 10    # wrong guesses per key per window, across all codes
_OTP_WINDOW       = timedelta(hours=1)
_OTP_COOLDOWN     = timedelta(seconds=30)
_otp_send_log: dict[str, list[datetime]] = {}
_otp_fail_log: dict[str, list[datetime]] = {}
_otp_lock = threading.Lock()


def _recent(log: dict, key: str) -> list:
    cutoff = datetime.now(timezone.utc) - _OTP_WINDOW
    events = [t for t in log.get(key, []) if t > cutoff]
    log[key] = events
    return events


def _check_otp_send(key: str) -> None:
    with _otp_lock:
        sends = _recent(_otp_send_log, key)
        now = datetime.now(timezone.utc)
        if sends and now - sends[-1] < _OTP_COOLDOWN:
            raise HTTPException(429, "Please wait a few seconds before requesting another code")
        if len(sends) >= _OTP_SEND_LIMIT or len(_recent(_otp_fail_log, key)) >= _OTP_FAIL_LIMIT:
            raise HTTPException(429, "Too many codes requested. Try again in an hour.")
        sends.append(now)


def _record_otp_failure(key: str) -> None:
    with _otp_lock:
        _recent(_otp_fail_log, key).append(datetime.now(timezone.utc))


_LOGIN_FAIL_LIMIT_EMAIL = 10   # failed logins per account per window
_LOGIN_FAIL_LIMIT_IP    = 50   # failed logins per client IP per window
_login_fail_log: dict[str, list[datetime]] = {}


def _check_login_allowed(email_key: str, ip_key: str) -> None:
    with _otp_lock:
        if (len(_recent(_login_fail_log, email_key)) >= _LOGIN_FAIL_LIMIT_EMAIL
                or len(_recent(_login_fail_log, ip_key)) >= _LOGIN_FAIL_LIMIT_IP):
            raise HTTPException(429, "Too many failed sign-in attempts. Try again later or sign in with a one-time code.")


def _record_login_failure(email_key: str, ip_key: str) -> None:
    now = datetime.now(timezone.utc)
    with _otp_lock:
        _recent(_login_fail_log, email_key).append(now)
        _recent(_login_fail_log, ip_key).append(now)


def _normalize_in_phone(raw: str) -> str:
    """'+91 98765-43210', '919876543210', '09876543210' -> '9876543210'."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise HTTPException(400, "Enter a valid 10-digit Indian mobile number")
    return digits


def _parse_device(ua: str) -> str:
    ua_lower = ua.lower()
    browser = "Unknown"
    if "chrome" in ua_lower and "edg" not in ua_lower:
        browser = "Chrome"
    elif "firefox" in ua_lower:
        browser = "Firefox"
    elif "safari" in ua_lower and "chrome" not in ua_lower:
        browser = "Safari"
    elif "edg" in ua_lower:
        browser = "Edge"
    os_name = "Unknown"
    if "windows" in ua_lower:
        os_name = "Windows"
    elif "macintosh" in ua_lower or "mac os" in ua_lower:
        os_name = "macOS"
    elif "android" in ua_lower:
        os_name = "Android"
    elif "iphone" in ua_lower or "ipad" in ua_lower:
        os_name = "iOS"
    elif "linux" in ua_lower:
        os_name = "Linux"
    return f"{browser}, {os_name}"


def _create_session(user_id: int, request: Request, db: Session) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    session = SessionModel(
        user_id=user_id, token_hash=token_hash,
        device_name=_parse_device(ua), ip_address=ip,
        is_current=True,
    )
    db.add(session)
    db.commit()
    return token


def _ensure_settings(user_id: int, db: Session) -> UserSettings:
    settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not settings:
        settings = UserSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


SESSION_IDLE_TTL = timedelta(days=int(os.getenv("SESSION_IDLE_DAYS", "30")))


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid authorization header")
    token = auth_header[7:]
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session = db.query(SessionModel).filter(
        SessionModel.token_hash == token_hash,
        SessionModel.revoked == False,
    ).first()
    if not session:
        raise HTTPException(401, "Invalid or expired session")
    now = datetime.now(timezone.utc)
    last = session.last_active_at or session.created_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is not None and now - last > SESSION_IDLE_TTL:
        session.revoked = True
        db.commit()
        raise HTTPException(401, "Session expired. Please sign in again.")
    session.last_active_at = now
    db.commit()
    user = db.query(User).filter(User.id == session.user_id).first()
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require_owner(email: str, user: User = Depends(get_current_user)) -> User:
    """Path-level guard: the session's user must own the {email} in the URL."""
    if user.email != email:
        raise HTTPException(403, "Not allowed to access another user's data")
    return user


def _optional_user(request: Request, db: Session) -> "User | None":
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


# ── Password hashing (stdlib PBKDF2) ─────────────────────────────────────────
_PBKDF2_ITERS = 600_000
_OTP_MAX_ATTEMPTS = 5


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _PBKDF2_ITERS).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERS}${salt}${digest}"


def _verify_password(password: str, stored: "str | None") -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        _, iters, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters)).hex()
        return hmac.compare_digest(calc, digest)
    return False  # legacy plaintext rows are hashed at startup; anything else is invalid


def _hash_legacy_passwords() -> None:
    """Older databases stored plaintext passwords. Hash them once at startup
    so the login path never has to compare plaintext."""
    db = SessionLocal()
    try:
        legacy = db.query(User).filter(
            User.password.isnot(None), ~User.password.startswith("pbkdf2_sha256$")
        ).all()
        for u in legacy:
            u.password = _hash_password(u.password)
        if legacy:
            db.commit()
            print(f"[Migration] Hashed {len(legacy)} legacy plaintext password(s)")
    finally:
        db.close()


# ── Email OTP helper ──────────────────────────────────────────────────────────

def _send_otp_email(to_email: str, otp: str):
    if not SMTP_USER or not SMTP_PASS:
        print(f"[OTP] Email:{to_email}  Code:{otp}  (set SMTP_USER/SMTP_PASS for real delivery)")
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"{otp} — Your FINVY Verification Code"
        msg["From"]    = f"FINVY <{SMTP_USER}>"
        msg["To"]      = to_email
        msg.attach(MIMEText(f"Your FINVY code: {otp}\nExpires in 10 minutes.", "plain"))
        msg.attach(MIMEText(f"""
<div style="font-family:system-ui;max-width:480px;margin:0 auto;padding:40px 24px;
            background:#0a0a0f;color:#f0f0f8;border-radius:16px;">
  <h1 style="font-size:32px;font-weight:900;margin:0 0 4px;">FINVY</h1>
  <p style="font-size:15px;color:rgba(255,255,255,.6);margin:24px 0;">
    Your one-time verification code:
  </p>
  <div style="background:rgba(34,211,238,.08);border:1px solid rgba(34,211,238,.25);
              border-radius:12px;padding:24px;text-align:center;margin-bottom:24px;">
    <span style="font-size:42px;font-weight:900;font-family:monospace;
                 letter-spacing:.12em;color:#22d3ee;">{otp}</span>
  </div>
  <p style="font-size:13px;color:rgba(255,255,255,.35);">
    Expires in <strong>10 minutes</strong>.
  </p>
</div>
        """, "html"))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
            s.ehlo()
            s.starttls()
            s.login(SMTP_USER, SMTP_PASS)
            s.sendmail(SMTP_USER, to_email, msg.as_string())
        print(f"[OTP] ✅ Email sent to {to_email}")
    except smtplib.SMTPAuthenticationError:
        print(f"[OTP] ❌ Gmail auth failed — use App Password. Fallback OTP:{otp}")
    except Exception as e:
        print(f"[OTP] ❌ {e}  Fallback OTP:{otp}")


# ── SMS OTP helper ────────────────────────────────────────────────────────────

def _send_otp_sms(phone: str, otp: str):
    pc = phone.strip().lstrip("+").lstrip("91").lstrip("0").strip()
    if not pc.isdigit() or len(pc) != 10:
        print(f"[SMS] ❌ Invalid number: {phone}")
        return
    if not FAST2SMS_KEY:
        print(f"[SMS] Phone:+91{pc}  OTP:{otp}  (set FAST2SMS_KEY for real delivery)")
        return
    try:
        r = req_lib.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": FAST2SMS_KEY, "Content-Type": "application/json"},
            json={
                "route":    "q",
                "message":  f"Your FINVY code is {otp}. Valid 10 min. Do not share.",
                "language": "english",
                "flash":    0,
                "numbers":  pc,
            },
            timeout=10,
        )
        d = r.json()
        print(f"[SMS] {'✅' if d.get('return') else '❌'} +91{pc}: {d}")
    except Exception as e:
        print(f"[SMS] ❌ {e}  OTP:{otp}")
