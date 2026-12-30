"""Django settings for the ARANEA project.

All deployment-specific values are read from environment variables; see
the "Configuration" section of the README. Outside development the signing
key must come from the environment: with DEBUG disabled, a missing or
placeholder DJANGO_SECRET_KEY fails startup with ImproperlyConfigured
instead of silently running with a guessable key.

An optional `.env` file (gitignored) in the project root is loaded first;
variables already present in the real environment always win over `.env`.
"""

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Secret key values that mean "the environment still holds a placeholder".
_SECRET_KEY_PLACEHOLDERS = {"", "changeme", "change-me", "secret", "secretkey"}
_DEV_KEY_PREFIX = "django-insecure-"


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from an optional .env file into the environment.

    Empty lines and `#` comments are skipped. A matched pair of surrounding
    single or double quotes is removed; unmatched quotes are preserved.
    `os.environ.setdefault` keeps any value already exported in the shell.
    """
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in ("'", '"')
        ):
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def env_debug(env) -> bool:
    """DEBUG is enabled only when the environment explicitly enables it."""
    return env.get("DJANGO_DEBUG", "").strip().lower() in ("1", "true", "yes")


def env_bool(env, key: str, default: bool) -> bool:
    """Read an explicit boolean, retaining the safe default if invalid."""
    value = env.get(key, "").strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    return default


def _is_placeholder_key(key: str) -> bool:
    lowered = key.strip().lower()
    return (
        lowered in _SECRET_KEY_PLACEHOLDERS
        or lowered.startswith(_DEV_KEY_PREFIX)
        or "change-me" in lowered
    )


def resolve_secret_key(env, *, debug: bool, testing: bool = False) -> str:
    """Return the signing key from the environment.

    With DEBUG enabled (or while running the test suite, which never
    serves real traffic) an unset key falls back to a development-only
    value. With DEBUG disabled the key must be set to a real random
    value: a missing or placeholder key raises ImproperlyConfigured so a
    misconfigured deployment fails at startup.
    """
    key = env.get("DJANGO_SECRET_KEY", "").strip()
    if key and not _is_placeholder_key(key):
        return key
    if debug or testing:
        return _DEV_KEY_PREFIX + "development-only-never-use-in-production"
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a random value when DJANGO_DEBUG is "
        "not enabled; a built-in development key is only allowed when "
        "DJANGO_DEBUG is explicitly enabled."
    )


load_env_file(BASE_DIR / ".env")

# Security
DEBUG = env_debug(os.environ)
# The test command (`uv run python manage.py test`) must work on a fresh
# checkout with no deployment configuration; it only ever runs against
# throwaway test databases and never serves traffic.
RUNNING_TESTS = sys.argv[1:2] == ["test"]
SECRET_KEY = resolve_secret_key(os.environ, debug=DEBUG, testing=RUNNING_TESTS)
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

# Development and tests keep Django's ordinary non-production behavior. The
# explicit defaults also prevent values from surviving a settings reload.
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_PROXY_SSL_HEADER = None
USE_X_FORWARDED_HOST = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

if not DEBUG and not RUNNING_TESTS:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool(
        os.environ, "DJANGO_SECURE_SSL_REDIRECT", default=True
    )
    SECURE_HSTS_SECONDS = max(
        0, int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
    )
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

    # Caddy is the sole public ingress and terminates TLS. Do not expose
    # Gunicorn directly: forwarded headers are trusted only behind that proxy.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # Django still validates the forwarded host against ALLOWED_HOSTS.
    USE_X_FORWARDED_HOST = env_bool(
        os.environ, "DJANGO_USE_X_FORWARDED_HOST", default=True
    )

    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "same-origin"

# Database: PostgreSQL. Empty USER/HOST connect as the OS user over the
# default local socket.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DJANGO_DB_NAME", "aranea"),
        "USER": os.environ.get("DJANGO_DB_USER", ""),
        "PASSWORD": os.environ.get("DJANGO_DB_PASSWORD", ""),
        "HOST": os.environ.get("DJANGO_DB_HOST", ""),
        "PORT": os.environ.get("DJANGO_DB_PORT", ""),
    }
}

# Procrastinate stores jobs in PostgreSQL and discovers each app's tasks.py.
# Research tasks are synchronous and blocking, so workers run one job at a time.
PROCRASTINATE_DATABASE_ALIAS = "default"
PROCRASTINATE_WORKER_DEFAULTS = {"concurrency": 1}
# Production normally delegates to a supervisor, never spawn from tests.
ARANEA_MOTOR_WEB = env_bool(os.environ, "ARANEA_MOTOR_WEB", default=DEBUG) and not RUNNING_TESTS

INSTALLED_APPS = [
    "procrastinate.contrib.django",
    # cuentas comes first so its custom `createsuperuser` shadows the one
    # from django.contrib.auth (earlier apps win command-name clashes).
    "cuentas.apps.CuentasConfig",
    "productos.apps.ProductosConfig",
    "informes.apps.InformesConfig",
    "composicion.apps.ComposicionConfig",
    "atributos.apps.AtributosConfig",
    "decisiones.apps.DecisionesConfig",
    "cribado.apps.CribadoConfig",
    "evidencia.apps.EvidenciaConfig",
    "validacion.apps.ValidacionConfig",
    "regulatorio.apps.RegulatorioConfig",
    "telemetria.apps.TelemetriaConfig",
    "ontologia.apps.OntologiaConfig",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "aranea.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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

WSGI_APPLICATION = "aranea.wsgi.application"

# Authentication
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# Static files (HTMX is served from static/vendor, no CDN at runtime)
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Laboratory report uploads
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "media/"

# Internationalization: the user-facing interface is Spanish only (spec
# S8). With no LocaleMiddleware, Django's own texts (form errors, admin,
# the login error) follow this language.
LANGUAGE_CODE = "es"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
