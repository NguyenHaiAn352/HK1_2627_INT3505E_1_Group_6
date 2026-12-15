import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env")



class Config:
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "development-only-change-me-use-env-in-prod"
    )

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", SECRET_KEY)

    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))
    )

    RATELIMIT_STORAGE_URI = os.getenv(
        "RATELIMIT_STORAGE_URI",
        os.getenv("REDIS_URL", "memory://"),
    )
    RATELIMIT_HEADERS_ENABLED = True
    AUTH_RATE_LIMIT = os.getenv("AUTH_RATE_LIMIT", "10 per minute")
    VOUCHER_RATE_LIMIT = os.getenv("VOUCHER_RATE_LIMIT", "30 per minute")
    DEALHUNTER_SEMANTIC_BACKEND = os.getenv(
        "DEALHUNTER_SEMANTIC_BACKEND",
        "tfidf",
    )
    CHROME_EXTENSION_ORIGINS = [
        value.strip()
        for value in os.getenv("CHROME_EXTENSION_ORIGINS", "").split(",")
        if value.strip()
    ]

    REFRESH_TOKEN_DAYS = int(
        os.getenv("REFRESH_TOKEN_DAYS", "30")
    )

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": int(os.getenv("DATABASE_POOL_RECYCLE", "300")),
    }

    AUTO_CREATE_DB = (
        os.getenv("AUTO_CREATE_DB", "false").lower() == "true"
    )

    CELERY_BROKER_URL = os.getenv(
        "CELERY_BROKER_URL",
        "redis://localhost:6379/0"
    )

    CELERY_RESULT_BACKEND = os.getenv(
        "CELERY_RESULT_BACKEND",
        "redis://localhost:6379/1"
    )

    # Google OAuth 2.0
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
    _PUBLIC_APP_ORIGIN = "https://hk1-2627-int3505e-1-group-6.onrender.com"
    GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")
    if not GOOGLE_REDIRECT_URI or "localhost" in GOOGLE_REDIRECT_URI:
        GOOGLE_REDIRECT_URI = _PUBLIC_APP_ORIGIN + "/api/v1/auth/google/callback"
    GOOGLE_EXTENSION_REDIRECT_ALLOWLIST = [
        value.strip()
        for value in (
            os.getenv("GOOGLE_EXTENSION_REDIRECT_ALLOWLIST", "")
            + ","
            + _PUBLIC_APP_ORIGIN
            + "/auth/google/callback,"
            + _PUBLIC_APP_ORIGIN
        ).split(",")
        if value.strip()
    ]

    GOOGLE_SCOPES = [
        "openid",
        "email",
        "profile",
    ]

    # Flask session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )

    PERMANENT_SESSION_LIFETIME = timedelta(minutes=10)