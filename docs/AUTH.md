# Authentication

Finvy supports four ways to sign in, and all of them end the same way: the backend issues an **opaque session token** that the frontend sends as `Authorization: Bearer <token>`.

- [Overview](#overview)
- [Sessions and tokens](#sessions-and-tokens)
- [Email and password](#email-and-password)
- [Email OTP (sign-up, passwordless login, reset)](#email-otp)
- [Phone OTP](#phone-otp)
- [Google OAuth](#google-oauth)
- [Multi-device sessions](#multi-device-sessions)
- [Authorization rules](#authorization-rules)
- [Security notes](#security-notes)

## Overview

[![Auth overview diagram](images/architecture/11-auth-overview.png)](images/architecture/11-auth-overview.svg)

> **Not JWT.** `python-jose` appeared in older requirement files but was never used. Tokens are random strings with server-side state, which makes revocation immediate.

## Sessions and tokens

`_create_session(user_id, request, db)`:

1. `token = secrets.token_urlsafe(32)`
2. Stores `sha256(token)` in `sessions.token_hash`, plus a device label parsed from the User-Agent (for example "Chrome, Windows"), the client IP and timestamps.
3. Returns the plain token once. It is never stored server-side.

`get_current_user` (a FastAPI dependency) checks the `Bearer` header, hashes the token, loads a non-revoked session, updates `last_active_at` and returns the `User`. A missing or unknown token gives **401**. A session idle for longer than `SESSION_IDLE_DAYS` (default 30) is revoked on its next use and also gets a 401.

On page load the frontend reads `finvy_session_token` from `localStorage`, sets it as the default axios header and calls `/api/auth/me`. On a 401 it clears the token and shows the landing page.

## Email and password

- **Hashing:** PBKDF2-HMAC-SHA256 from the Python standard library, 600,000 iterations, a 16-byte random salt, stored as `pbkdf2_sha256$<iterations>$<salt>$<hash>`, compared in constant time.
- **Legacy rows:** databases from earlier versions stored plain text. They are hashed once at startup (`_hash_legacy_passwords`); `_verify_password` only ever compares PBKDF2 hashes.
- **Lockout:** 10 failed logins per account or 50 per client IP within an hour return 429. Users can still sign in with an email code.
- **Minimum length:** 8 characters (enforced in `set-password` and the UI).
- Google-only accounts (`password = NULL`) get "This account uses Google Sign-In."

## Email OTP

The same OTP endpoints serve sign-up, passwordless login and password reset.

[![Sequence auth email otp diagram](images/architecture/seq-auth-email-otp.png)](images/architecture/seq-auth-email-otp.svg)

OTPs and the "verified" markers live **in process memory** (`_otp_store`, `_otp_verified`), so they are lost on restart and not shared between workers.

## Phone OTP

`POST /api/auth/send-phone-otp {phone}` normalises an Indian mobile number to 10 digits and sends a 6-digit code through the **Fast2SMS** bulk API (`route: q`), or prints it to the log if `FAST2SMS_KEY` is not set. `POST /api/auth/verify-phone-otp` checks it, with the same 10-minute expiry and 5-attempt limit. The profile screen then calls `POST /api/auth/profile/verify-phone` 🔒 to record the number, which only succeeds within 10 minutes of a successful `verify-phone-otp` for that same number, and only once.

Phone OTP verifies a phone number for an existing account. It does not create a session on its own.

## Google OAuth

[![Sequence auth google oauth diagram](images/architecture/seq-auth-google-oauth.png)](images/architecture/seq-auth-google-oauth.svg)

`GET /api/auth/google/status` tells the UI whether Google sign-in is configured. Without client credentials, `/google/login` returns 503.

Set `GOOGLE_REDIRECT_URI` to exactly the URI registered in the Google Cloud console (for Docker: `http://localhost/api/auth/google/callback`).

## Multi-device sessions

Every sign-in creates a new `sessions` row, so a user can be logged in on several devices at once. In **Profile, then Security**:

| Action | Endpoint |
|---|---|
| List up to 20 recent sessions, with the current one marked | `GET /api/auth/sessions` 🔒 |
| Revoke one device | `DELETE /api/auth/sessions/{id}` 🔒 |
| Sign out everywhere else | `POST /api/auth/sessions/revoke-others` 🔒 |
| Log out this device | `POST /api/auth/logout` 🔒 |

Revocation sets `revoked = true`, so the token stops working on its next request.

## Authorization rules

| Route kind | Rule |
|---|---|
| Any path containing `{email}` (portfolio, orders, wallet, trading config, watchlist, profile read) | `require_owner`: valid session **and** `session.user.email == {email}`, otherwise 401 or 403 |
| Routes with `email` in the body (`/api/auth/profile`, `/profile/verify-phone`, `/delete-account`, `/api/agent/chat`) | Valid session and matching email |
| `/api/auth/set-password` | A verified OTP for that email in the last 10 minutes, **or** a matching session |
| `/api/auth/delete-account` | Matching session, plus the password check for password accounts |
| Market data, RAG status, ingestion and chat, RLHF, model status | Public (no user data) |

These rules are covered by `backend/tests/test_auth_guard.py` and `test_sessions.py`.

## Security notes

Known gaps worth fixing before any real deployment (also listed in [SECURITY.md](../SECURITY.md)):

- **The OAuth token is passed in the redirect URL query.** It is cleared from the address bar straight away, but may still land in browser history or proxy logs. A short-lived one-time code exchanged by `POST` would be better.
- **OTP limits are per email or phone, in memory.** Each code allows 5 wrong guesses; on top of that a key can request 5 codes an hour (30 s apart) and is blocked from new codes after 10 wrong guesses in an hour, so re-sending does not reset the guess budget. Password login has its own per-account and per-IP failure limits (see above). All limits are per process; behind several workers, add `limit_req` in nginx ([DEPLOYMENT.md](DEPLOYMENT.md)).
- **OTP state is in memory**, which breaks with several API workers.
- **Tokens live in `localStorage`**, so an XSS bug could read them. HttpOnly cookies would be stronger.
- The RAG and RLHF endpoints now require a session, but any signed-in user can still spend Gemini quota. Add per-user limits before exposing the app publicly.
