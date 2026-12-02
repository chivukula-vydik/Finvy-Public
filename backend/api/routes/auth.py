import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from api.config import (
    FRONTEND_URL,
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
)
from api.db import Profile, SessionModel, Stock, User, get_db
from api.schemas import (
    DeleteAccount,
    LoginRequest,
    OTPRequest,
    OTPVerify,
    PhoneOTPRequest,
    PhoneOTPVerify,
    ProfileSave,
    SetPassword,
    SettingsUpdate,
)
from api.security import (
    _OTP_MAX_ATTEMPTS,
    _check_login_allowed,
    _check_otp_send,
    _create_session,
    _ensure_settings,
    _hash_password,
    _make_state,
    _normalize_in_phone,
    _optional_user,
    _otp_store,
    _otp_verified,
    _phone_otp_store,
    _phone_verified,
    _record_login_failure,
    _record_otp_failure,
    _send_otp_email,
    _send_otp_sms,
    _verify_password,
    _verify_state,
    get_current_user,
    require_owner,
)

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  GOOGLE OAUTH ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/auth/google/login")
async def google_login():
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(503, "Google OAuth credentials missing in .env")
    params = {
        "client_id":     GOOGLE_CLIENT_ID,
        "redirect_uri":  GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope":         "openid email profile",
        "state":         _make_state(),
        "access_type":   "online",
        "prompt":        "select_account",
    }
    return RedirectResponse(
        "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    )


@router.get("/api/auth/me")
def auth_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    settings = _ensure_settings(user.id, db)
    return {
        "email":         user.email,
        "display_name":  user.display_name or "",
        "avatar_url":    user.avatar_url or "",
        "auth_provider": user.auth_provider,
        "profile": {
            "full_name":  profile.full_name if profile else "",
            "phone":      profile.phone if profile else "",
            "experience": profile.experience if profile else "",
        } if profile else None,
        "settings": {
            "language":            settings.language,
            "theme":               settings.theme,
            "currency_format":     settings.currency_format,
            "number_format":       settings.number_format,
            "default_chart_period": settings.default_chart_period,
            "notif_email_orders":  settings.notif_email_orders,
            "notif_email_weekly":  settings.notif_email_weekly,
            "notif_push_enabled":  settings.notif_push_enabled,
            "notif_inapp_enabled": settings.notif_inapp_enabled,
        },
    }


@router.get("/api/auth/sessions")
def list_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    sessions = db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
    ).order_by(SessionModel.created_at.desc()).limit(20).all()
    return [{
        "id":             s.id,
        "device_name":    s.device_name,
        "ip_address":     s.ip_address,
        "created_at":     s.created_at.isoformat() if s.created_at else None,
        "last_active_at": s.last_active_at.isoformat() if s.last_active_at else None,
        "is_current":     s.token_hash == current_hash,
        "revoked":        s.revoked,
    } for s in sessions]


@router.delete("/api/auth/sessions/{session_id}")
def revoke_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(SessionModel).filter(
        SessionModel.id == session_id,
        SessionModel.user_id == user.id,
        SessionModel.revoked == False,
    ).first()
    if not session:
        raise HTTPException(404, "Session not found")
    session.revoked = True
    db.commit()
    return {"status": "revoked"}


@router.post("/api/auth/sessions/revoke-others")
def revoke_other_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
        SessionModel.token_hash != current_hash,
        SessionModel.revoked == False,
    ).update({"revoked": True})
    db.commit()
    return {"status": "revoked_others"}


@router.post("/api/auth/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_token = request.headers.get("authorization", "")[7:]
    current_hash = hashlib.sha256(auth_token.encode()).hexdigest()
    session = db.query(SessionModel).filter(SessionModel.token_hash == current_hash).first()
    if session:
        session.revoked = True
        db.commit()
    return {"status": "logged_out"}


@router.get("/api/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _ensure_settings(user.id, db)
    return {
        "language":             s.language,
        "theme":                s.theme,
        "currency_format":      s.currency_format,
        "number_format":        s.number_format,
        "default_chart_period": s.default_chart_period,
        "notif_email_orders":   s.notif_email_orders,
        "notif_email_weekly":   s.notif_email_weekly,
        "notif_push_enabled":   s.notif_push_enabled,
        "notif_inapp_enabled":  s.notif_inapp_enabled,
    }


@router.put("/api/settings")
def update_settings(body: SettingsUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _ensure_settings(user.id, db)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(s, field, value)
    db.commit()
    return {"status": "updated"}


@router.get("/api/auth/google/callback")
async def google_callback(
    request: Request,
    code:  str = "",
    state: str = "",
    error: str = "",
    db:    Session = Depends(get_db),
):
    if error:
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error={error}")
    if not _verify_state(state):
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error=invalid_state")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code":          code,
                    "client_id":     GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "redirect_uri":  GOOGLE_REDIRECT_URI,
                    "grant_type":    "authorization_code",
                },
            )
            token_res.raise_for_status()
            tokens = token_res.json()
            userinfo_res = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            userinfo_res.raise_for_status()
            user_info = userinfo_res.json()
    except Exception:
        return RedirectResponse(f"{FRONTEND_URL}?oauth_error=token_exchange_failed")

    google_id    = user_info["sub"]
    email        = user_info["email"]
    display_name = user_info.get("name", "")
    avatar_url   = user_info.get("picture", "")

    is_new_user = False
    user = db.query(User).filter(User.google_id == google_id).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.google_id     = google_id
            user.auth_provider = "google"
            if not user.avatar_url:
                user.avatar_url   = avatar_url
            if not user.display_name:
                user.display_name = display_name
        else:
            is_new_user = True
            user = User(
                email=email, google_id=google_id, display_name=display_name,
                avatar_url=avatar_url, auth_provider="google",
            )
            db.add(user)
            db.flush()
            db.add(Profile(user_id=user.id, full_name=display_name, avatar_url=avatar_url))
    db.commit()
    token = _create_session(user.id, request, db)
    _ensure_settings(user.id, db)
    redirect_url = (
        f"{FRONTEND_URL}/"
        f"?token={token}"
        f"&email={quote(email)}"
        f"&is_new_user={'true' if is_new_user else 'false'}"
        f"&oauth_provider=google"
        f"&oauth_name={quote(display_name)}"
    )
    return RedirectResponse(redirect_url)


@router.get("/api/auth/google/status")
def google_status():
    return {"configured": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)}


# ═══════════════════════════════════════════════════════════════════════════════
#  AUTH ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/login")
def login(user: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email_key = f"login:{user.email.strip().lower()}"
    ip_key    = f"login-ip:{request.client.host if request.client else ''}"
    _check_login_allowed(email_key, ip_key)
    db_user = db.query(User).filter(User.email == user.email).first()
    if not db_user:
        _record_login_failure(email_key, ip_key)
        raise HTTPException(401, "Invalid credentials")
    if db_user.password is None:
        raise HTTPException(401, "This account uses Google Sign-In.")
    if not _verify_password(user.password, db_user.password):
        _record_login_failure(email_key, ip_key)
        raise HTTPException(401, "Invalid credentials")
    token = _create_session(db_user.id, request, db)
    _ensure_settings(db_user.id, db)
    return {
        "token":         token,
        "email":         db_user.email,
        "display_name":  db_user.display_name or "",
        "avatar_url":    db_user.avatar_url or "",
        "auth_provider": db_user.auth_provider,
    }


@router.post("/api/auth/send-otp")
def send_otp(body: OTPRequest, db: Session = Depends(get_db)):
    _check_otp_send(f"email:{body.email.strip().lower()}")
    otp     = str(secrets.randbelow(900000) + 100000)
    expires = datetime.now(timezone.utc) + timedelta(minutes=10)
    _otp_store[body.email] = {"otp": otp, "expires": expires, "attempts": 0}
    _send_otp_email(body.email, otp)
    existing = db.query(User).filter(User.email == body.email).first()
    return {"status": "sent", "is_new_user": existing is None}


@router.post("/api/auth/verify-otp")
def verify_otp(body: OTPVerify, request: Request, db: Session = Depends(get_db)):
    record = _otp_store.get(body.email)
    if not record:
        raise HTTPException(400, "No OTP requested for this email")
    if datetime.now(timezone.utc) > record["expires"]:
        del _otp_store[body.email]
        raise HTTPException(400, "OTP expired — please request a new one")
    if not hmac.compare_digest(record["otp"], body.otp.strip()):
        _record_otp_failure(f"email:{body.email.strip().lower()}")
        record["attempts"] = record.get("attempts", 0) + 1
        if record["attempts"] >= _OTP_MAX_ATTEMPTS:
            del _otp_store[body.email]
            raise HTTPException(400, "Too many incorrect attempts — please request a new code")
        raise HTTPException(400, "Incorrect code — please try again")
    del _otp_store[body.email]
    _otp_verified[body.email] = datetime.now(timezone.utc) + timedelta(minutes=10)
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        token = _create_session(existing.id, request, db)
        _ensure_settings(existing.id, db)
        return {"status": "verified", "is_new_user": False, "token": token, "email": body.email}
    return {"status": "verified", "is_new_user": True, "token": None}


@router.post("/api/auth/set-password")
def set_password(body: SetPassword, request: Request, db: Session = Depends(get_db)):
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    verified_until = _otp_verified.pop(body.email, None)
    if not (verified_until and verified_until > datetime.now(timezone.utc)):
        session_user = _optional_user(request, db)
        if not session_user or session_user.email != body.email:
            raise HTTPException(403, "Verify your email with a one-time code first")
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        existing.password = _hash_password(body.password)
        db.commit()
        return {"status": "updated"}
    new_user = User(email=body.email, password=_hash_password(body.password))
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    db.add(Profile(user_id=new_user.id))
    db.commit()
    return {"status": "created"}


@router.post("/api/auth/send-phone-otp")
def send_phone_otp(body: PhoneOTPRequest):
    pc = _normalize_in_phone(body.phone)
    _check_otp_send(f"phone:{pc}")
    otp = str(secrets.randbelow(900000) + 100000)
    _phone_otp_store[pc] = {"otp": otp, "expires": datetime.now(timezone.utc) + timedelta(minutes=10), "attempts": 0}
    _send_otp_sms(pc, otp)
    return {"status": "sent"}


@router.post("/api/auth/verify-phone-otp")
def verify_phone_otp(body: PhoneOTPVerify):
    pc = _normalize_in_phone(body.phone)
    record = _phone_otp_store.get(pc)
    if not record:
        raise HTTPException(400, "No OTP requested for this number")
    if datetime.now(timezone.utc) > record["expires"]:
        del _phone_otp_store[pc]
        raise HTTPException(400, "OTP expired — please request a new one")
    if not hmac.compare_digest(record["otp"], body.otp.strip()):
        _record_otp_failure(f"phone:{pc}")
        record["attempts"] = record.get("attempts", 0) + 1
        if record["attempts"] >= _OTP_MAX_ATTEMPTS:
            del _phone_otp_store[pc]
            raise HTTPException(400, "Too many incorrect attempts — please request a new code")
        raise HTTPException(400, "Incorrect code — please try again")
    del _phone_otp_store[pc]
    _phone_verified[pc] = datetime.now(timezone.utc) + timedelta(minutes=10)
    return {"status": "verified", "phone": f"+91{pc}"}


@router.post("/api/auth/profile")
def save_profile(body: ProfileSave, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to edit another user's profile")
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not profile:
        profile = Profile(user_id=user.id)
        db.add(profile)
    for attr in ['full_name', 'phone', 'dob', 'city', 'experience', 'capital', 'bio', 'avatar_url']:
        v = getattr(body, attr)
        if v is not None:
            setattr(profile, attr, v)
    if body.style is not None:
        profile.style = json.dumps(body.style)
    if body.risk is not None:
        profile.risk = body.risk
    if body.goal is not None:
        profile.goal = json.dumps(body.goal)
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "saved"}


@router.post("/api/auth/profile/verify-phone")
def mark_phone_verified(body: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    email = body.get("email")
    phone = body.get("phone")
    if not email or not phone:
        raise HTTPException(400, "email and phone required")
    if user.email != email:
        raise HTTPException(403, "Not allowed to edit another user's profile")
    pc = _normalize_in_phone(phone)
    verified_until = _phone_verified.pop(pc, None)
    if not (verified_until and verified_until > datetime.now(timezone.utc)):
        raise HTTPException(403, "Verify this number with a one-time code first")
    phone = f"+91{pc}"
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not profile:
        profile = Profile(user_id=user.id)
        db.add(profile)
    profile.phone          = phone
    profile.phone_verified = phone
    profile.updated_at     = datetime.now(timezone.utc)
    db.commit()
    return {"status": "phone_verified", "phone": phone}


@router.get("/api/auth/profile/{email}", dependencies=[Depends(require_owner)])
def get_profile(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    p    = db.query(Profile).filter(Profile.user_id == user.id).first()
    base = {
        "email":          email,
        "auth_provider":  user.auth_provider,
        "full_name":      None,
        "phone":          None,
        "phone_verified": None,
        "dob":            None,
        "city":           None,
        "experience":     None,
        "style":          [],
        "risk":           40,
        "goal":           [],
        "capital":        None,
        "bio":            None,
        "avatar_url":     user.avatar_url,
        "updated_at":     None,
    }
    if not p:
        return base
    return {
        **base,
        "full_name":      p.full_name,
        "phone":          p.phone,
        "phone_verified": p.phone_verified,
        "dob":            p.dob,
        "city":           p.city,
        "experience":     p.experience,
        "style":          json.loads(p.style or "[]"),
        "risk":           p.risk,
        "goal":           json.loads(p.goal or "[]"),
        "capital":        p.capital,
        "bio":            p.bio,
        "avatar_url":     p.avatar_url or user.avatar_url,
        "updated_at":     p.updated_at.isoformat() if p.updated_at else None,
    }


@router.post("/api/auth/delete-account")
def delete_account(body: DeleteAccount, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to delete another user's account")
    if user.password is not None and not _verify_password(body.password, user.password):
        raise HTTPException(401, "Incorrect password — account not deleted")
    db.query(Stock).filter(Stock.owner_id == user.id).delete()
    db.query(Profile).filter(Profile.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    return {"status": "deleted", "email": body.email}
