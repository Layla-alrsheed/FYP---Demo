"""
Django settings for the Blockchain-Based Personal Digital Identity Management System.

WHAT IS THIS FILE?
    Every Django project has one settings file. It is the single place that tells Django
    which apps exist, which database to use, and how requests are processed. Django imports
    this module once at startup, so anything defined here is available everywhere.

WHY DO WE READ FROM .env?
    Secrets (the Django secret key, the Pinata API token) must never be written into code
    that gets committed to git. We keep them in backend/.env, which is git-ignored, and load
    them here with python-dotenv. backend/../.env.example shows which keys are needed.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# HTTPS certificate trust
# ---------------------------------------------------------------------------
#
# WHY IS THIS HERE, AND WHY IS IT THE FIRST THING WE DO?
#     Python does not use the operating system's list of trusted certificate authorities.
#     It ships its own list (the `certifi` bundle), which contains the public CAs and
#     nothing else.
#
#     That becomes a problem on a machine running antivirus with HTTPS scanning — AVG,
#     Kaspersky, ESET and corporate proxies all do this. They sit between the application
#     and the internet, decrypt the traffic to inspect it, and re-encrypt it with their OWN
#     certificate. Windows trusts that certificate because the antivirus installed its root
#     CA into the system store. Python does not, because it never looks there.
#
#     The result is confusing: curl works, the browser works, `npm install` works — and
#     Python alone fails with "CERTIFICATE_VERIFY_FAILED: unable to get local issuer
#     certificate". This happened on the development machine and cost a full test run to
#     diagnose.
#
#     `truststore` makes Python read the operating system's certificate store, exactly as
#     curl and browsers do. Certificates are still fully verified — we are NOT disabling
#     verification, which would be a genuine security hole and would let anyone impersonate
#     Pinata. We are only teaching Python where the machine keeps its trusted authorities.
#
#     It must run before anything opens an HTTPS connection, which is why it sits at the top
#     of the settings file — the first module Django imports.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    # Not installed: fall back to Python's bundled certificates. Fine on a machine without
    # HTTPS inspection; on one with it, Pinata calls will fail with a certificate error and
    # `pip install truststore` is the fix.
    pass

# BASE_DIR is the "backend/" folder. Everything else is built relative to it, so the project
# works no matter which directory you run it from.
BASE_DIR = Path(__file__).resolve().parent.parent

# Read backend/.env into the process environment, so os.getenv() below can see it.
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    """Read a comma-separated environment variable into a Python list.

    CORS_ALLOWED_ORIGINS is stored in .env as one string:
        "http://localhost:5173,http://127.0.0.1:5173"
    but Django needs it as a list. This helper does that conversion and drops blanks.
    """
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

# Used to sign JWTs and any signed cookie. If this leaks, tokens can be forged.
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")

# DEBUG=True shows a detailed error page. Never true on a real server.
DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() == "true"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
#
# WHY IS THE PROJECT SPLIT INTO APPS?
#     A Django "app" is a folder that owns one area of the system: its models, its views,
#     its URLs. Splitting the project this way means the credential code does not get mixed
#     into the verification code, and a student can open one folder and understand one
#     workflow. Our apps map almost one-to-one onto the five FYP workflows.

INSTALLED_APPS = [
    # Django's own built-in apps
    "django.contrib.admin",         # the /admin/ site — we use it to assign user roles
    "django.contrib.auth",          # the permission and user framework
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third-party
    "rest_framework",               # turns Django views into a JSON REST API
    "corsheaders",                  # lets the React dev server call this API

    # Our apps
    "accounts",                     # User model, wallet authentication, roles
    "identities",                   # Flow A — identity registration
    "credentials",                  # Flow B — credential issuance
    "verification",                 # Flow D — verification
    "blockchain",                   # web3.py service: all contract reads live here
    "ipfs",                         # Pinata upload/download + SHA-256
]


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
#
# Middleware is a chain every request passes through before reaching a view, and every
# response passes back through on the way out. Order matters.

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # CORS must sit high in the list so it can add its headers to every response,
    # including redirects and errors.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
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


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
#
# SQLite is a single file (db.sqlite3). No server to install, easy to delete and recreate
# during development, and more than enough for an FYP prototype.

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
#
# THIS IS AN IMPORTANT LINE.
#     By default Django's user is identified by a username and a password. In this project a
#     user is identified by their Ethereum WALLET ADDRESS, and there is no password at all —
#     they prove who they are by signing a message with MetaMask. So we replace Django's
#     built-in user with our own model. This must be set BEFORE the first migration is run,
#     because it changes the shape of the database.

AUTH_USER_MODEL = "accounts.User"


# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    # How DRF decides who is making a request: it looks for an
    # "Authorization: Bearer <token>" header and validates the JWT.
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    # By default every endpoint requires a logged-in user. Endpoints that must be public
    # (the login and nonce endpoints, the health check) opt out individually with
    # permission_classes = [AllowAny]. Defaulting to "closed" is safer than defaulting to
    # "open" — if we forget to protect a new endpoint, it stays protected.
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}

from datetime import timedelta  # noqa: E402  (kept next to the setting that uses it)

SIMPLE_JWT = {
    # Short-lived access token, longer-lived refresh token. If an access token is stolen it
    # stops working within the hour.
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    # Our User model's primary key is still "id"; the wallet address is a separate field.
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
#
# WHY IS THIS NEEDED?
#     React runs on http://localhost:5173 and Django on http://localhost:8000. Browsers treat
#     different ports as different origins and block the request unless the server explicitly
#     allows it. These settings are that permission.

CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)


# ---------------------------------------------------------------------------
# Blockchain and IPFS
# ---------------------------------------------------------------------------
#
# These are read by blockchain/services.py and ipfs/services.py. Keeping them here means
# there is one place to look when the demo machine changes.

BLOCKCHAIN_RPC_URL = os.getenv("BLOCKCHAIN_RPC_URL", "http://127.0.0.1:7545")
BLOCKCHAIN_CHAIN_ID = int(os.getenv("BLOCKCHAIN_CHAIN_ID", "1337"))
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")

PINATA_JWT = os.getenv("PINATA_JWT", "")
PINATA_GATEWAY = os.getenv("PINATA_GATEWAY", "https://gateway.pinata.cloud")


# ---------------------------------------------------------------------------
# Files, i18n, static
# ---------------------------------------------------------------------------

# Uploaded identity documents are streamed to IPFS, but Django needs a place to buffer them.
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Reject uploads larger than 10 MB — an identity document should never be bigger than this,
# and it stops someone exhausting the server's memory with a huge file.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
