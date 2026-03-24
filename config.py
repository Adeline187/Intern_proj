import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "fallback-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get("MYSQL_DB_URI")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ── Session / Cookie hardening ─────────────────────────────────────────
    SESSION_COOKIE_HTTPONLY  = True          # JS cannot read the cookie
    SESSION_COOKIE_SAMESITE  = 'Lax'        # Mitigates CSRF on cross-origin navigations
    SESSION_COOKIE_SECURE    = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)

    # ── CSRF (Flask-WTF) ───────────────────────────────────────────────────
    WTF_CSRF_TIME_LIMIT = 3600              # Token valid for 1 hour
    WTF_CSRF_SSL_STRICT = False             # Relax for local dev (set True in prod)

    # ── Rate limiting (Flask-Limiter) ──────────────────────────────────────
    RATELIMIT_DEFAULT         = "200 per day;60 per hour"
    RATELIMIT_STORAGE_URL     = "memory://"
    RATELIMIT_STRATEGY        = "fixed-window"
