import os

# ── Model path (the trained model itself runs in the AI engine) ─────────────
_MODEL_DIR = os.path.join(os.path.dirname(__file__), "ml")

# ── Gemini config ────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# ── Google OAuth config ───────────────────────────────────────────────────────
GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID",     "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI  = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "http://localhost/api/auth/google/callback",
)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
AI_ENGINE_URL = os.getenv("AI_ENGINE_URL", "http://127.0.0.1:5000")

_STATE_SECRET = os.getenv("STATE_SECRET", os.getenv("SESSION_SECRET", "finvy-state-secret-change-in-prod"))


# ── Config ────────────────────────────────────────────────────────────────────
SMTP_HOST    = os.getenv("SMTP_HOST",    "smtp.gmail.com")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER",    "")
SMTP_PASS    = os.getenv("SMTP_PASS",    "")
FAST2SMS_KEY = os.getenv("FAST2SMS_KEY", "")
