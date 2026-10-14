"""
Django settings for config project.
Production-ready with CORS, DRF, and env-based config for Render/Vercel.
"""
import os
from pathlib import Path

import environ

# Build paths
BASE_DIR = Path(__file__).resolve().parent.parent

# ── Env ──────────────────────────────────────────────────────────
env = environ.Env(
    DEBUG=(bool, False),
    SECRET_KEY=(str, "django-insecure-dev-only-change-in-production"),
    ALLOWED_HOSTS=(list, []),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
    DATABASE_URL=(str, ""),
    AUDIT_DATABASE_URL=(str, ""),
    FRONTEND_URL=(str, ""),
)

# Read .env if present (local dev); on Render/Vercel env vars are injected
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
# In production ALLOWED_HOSTS must be set; for local dev allow localhost
_default_hosts = ["localhost", "127.0.0.1", ".onrender.com", ".vercel.app"]
ALLOWED_HOSTS = env("ALLOWED_HOSTS") or _default_hosts
if DEBUG and not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["*"]

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "django_filters",
    # Local
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serve static in prod
    "corsheaders.middleware.CorsMiddleware",        # ← must be as high as possible
    "django.middleware.common.CommonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "api.middleware.AuditMiddleware",  # request + error logging (after auth)
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ── Database ─────────────────────────────────────────────────────
# Uses DATABASE_URL if set (Render Postgres), else falls back to sqlite
import dj_database_url

if env("DATABASE_URL"):
    DATABASES = {
        "default": dj_database_url.parse(
            env("DATABASE_URL"), conn_max_age=600, ssl_require=not DEBUG
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# ── Audit database (telemetry only) ────────────────────────────────
# Own SQLite file by default; set AUDIT_DATABASE_URL for Postgres.
# The router (api.routers.AuditRouter) sends only RequestLog/AuditLog here —
# they carry no foreign keys, so nothing else is affected.
if env("AUDIT_DATABASE_URL"):
    DATABASES["audit"] = dj_database_url.parse(
        env("AUDIT_DATABASE_URL"), conn_max_age=600, ssl_require=not DEBUG
    )
else:
    DATABASES["audit"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "audit.sqlite3",
    }

DATABASE_ROUTERS = ["api.routers.AuditRouter"]

# ── Password validation ──────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ── Internationalization ─────────────────────────────────────────
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

# ── Static files ─────────────────────────────────────────────────
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

# ── Media (uploaded PDF attachments) ─────────────────────────────
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ── Audit retention (days) ─────────────────────────────────────────
# Request logs are high-volume telemetry → short life. Audit entries are the
# legal trail (delete snapshots live here) → long life.
AUDIT_REQUEST_RETENTION_DAYS = int(os.getenv("AUDIT_REQUEST_RETENTION_DAYS", "30"))
AUDIT_LOG_RETENTION_DAYS = int(os.getenv("AUDIT_LOG_RETENTION_DAYS", "365"))

# ── DRF + JWT + Pagination ─────────────────────────────────────
from datetime import timedelta

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),  # shared MPDC account — long shift
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ── CORS ─────────────────────────────────────────────────────────
# Local dev defaults — override with CORS_ALLOWED_ORIGINS env var in prod
_default_cors = [
    "http://localhost:5173",  # SvelteKit dev
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://fg0083hc-5173.asse.devtunnels.ms",
    "https://fg0083hc-5174.asse.devtunnels.ms"
]

# FRONTEND_URL is the single production frontend origin (Vercel)
_frontend_url = env("FRONTEND_URL")
if _frontend_url:
    _default_cors.append(_frontend_url.rstrip("/"))

_cors_env = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOWED_ORIGINS = _cors_env if _cors_env else _default_cors

# Allow extra origins via comma-separated env without code change
# e.g. CORS_ALLOWED_ORIGINS=https://mpdc.vercel.app,https://mpdc.onrender.com
if isinstance(CORS_ALLOWED_ORIGINS, str):
    CORS_ALLOWED_ORIGINS = [o.strip() for o in CORS_ALLOWED_ORIGINS.split(",") if o.strip()]

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_METHODS = ["DELETE", "GET", "OPTIONS", "PATCH", "POST", "PUT"]
CORS_ALLOW_HEADERS = [
    "accept",
    "accept-encoding",
    "authorization",
    "content-type",
    "dnt",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
]

# CSRF — needed if frontend sends cookies/sessions
_csrf_env = env("CSRF_TRUSTED_ORIGINS")
if _csrf_env:
    CSRF_TRUSTED_ORIGINS = _csrf_env if isinstance(_csrf_env, list) else [o.strip() for o in _csrf_env.split(",")]
elif _frontend_url:
    CSRF_TRUSTED_ORIGINS = [_frontend_url.rstrip("/")]
else:
    CSRF_TRUSTED_ORIGINS = []

# ── Security (prod only) ─────────────────────────────────────────
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "false").lower() == "true"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# ── Email ────────────────────────────────────────────────────────
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
