import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict

BASE_DIR = Path(__file__).resolve().parent.parent
from dotenv import load_dotenv
load_dotenv(BASE_DIR / '.env')
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "lab9-local-development-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
_render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
_extra_hosts = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
ALLOWED_HOSTS += _extra_hosts + ([_render_host] if _render_host else [])
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1", "testserver")]
if not DEBUG:
    if SECRET_KEY == "lab9-local-development-key":
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG=0.")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth",
                  "django.contrib.contenttypes", "django.contrib.sessions",
                  "django.contrib.messages", "django.contrib.staticfiles", "store", "reports"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware",
              "whitenoise.middleware.WhiteNoiseMiddleware",
              "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware",
              "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware",
              "django.contrib.messages.middleware.MessageMiddleware",
              "django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates",
              "APP_DIRS": True, "OPTIONS": {"context_processors": [
                  "django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth",
                  "django.contrib.messages.context_processors.messages",
                  "store.context_processors.shop"]}}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("DB_NAME", "lab9_shop"),
    "USER": os.environ.get("DB_USER", "postgres"),
    "PASSWORD": os.environ.get("DB_PASSWORD", ""),
    "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
    "PORT": os.environ.get("DB_PORT", "5432"),
    "OPTIONS": {"options": "-c statement_timeout=15000 -c lock_timeout=10000", "connect_timeout":5},
    "TEST": {"NAME": os.environ.get("DB_TEST_NAME", "test_lab12_qadam")},
}}
database_url = os.environ.get("DATABASE_URL", "").strip().strip("'\"").strip()
if not database_url and not DEBUG:
    raise ImproperlyConfigured("DATABASE_URL is not set. Add the Neon URL in Render -> Environment.")
if database_url:
    if not database_url.startswith(("postgres://", "postgresql://")):
        raise ImproperlyConfigured("DATABASE_URL must be a PostgreSQL URL.")
    try:
        cloud = conninfo_to_dict(database_url)
    except ProgrammingError:
        raise ImproperlyConfigured("DATABASE_URL is invalid.") from None
    if not cloud.get("host") or not cloud.get("dbname"):
        raise ImproperlyConfigured("DATABASE_URL must include a host and database name.")
    cloud_options = DATABASES["default"]["OPTIONS"].copy()
    for key in ("sslmode", "channel_binding"):
        if key in cloud:
            cloud_options[key] = cloud[key]
    cloud_options.setdefault("sslmode", "require")
    DATABASES["default"].update(
        NAME=cloud["dbname"],
        USER=cloud.get("user", ""),
        PASSWORD=cloud.get("password", ""),
        HOST=cloud["host"],
        PORT=cloud.get("port", "5432"),
        OPTIONS=cloud_options,
    )
REPORT_DB_USER = os.environ.get('REPORT_DB_USER', 'qadam_report_ro')
REPORT_DB_PASSWORD = os.environ.get('REPORT_DB_PASSWORD', '')
LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'http://127.0.0.1:11434/v1')
LLM_API_KEY = os.environ.get('LLM_API_KEY', 'ollama')
LLM_MODEL = os.environ.get('LLM_MODEL', 'qwen2.5-coder:1.5b')
LLM_TIMEOUT = int(os.environ.get('LLM_TIMEOUT', '120'))
REPORTS_TESTING = False
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "kk"
TIME_ZONE = "Asia/Qyzylorda"
USE_TZ = True
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "shop@example.com"
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
INSTALLED_APPS += ['django.contrib.postgres', 'rest_framework']
# Lab 13: N=11 => e5-base / 768 dimensions / 400 characters.
EMBEDDING_MODEL = 'intfloat/multilingual-e5-base'
EMBEDDING_CACHE = BASE_DIR / 'tmp' / 'embedding_models'
CHUNK_MAX_CHARS = 400
RAG_MAX_DIST = float(os.environ.get('RAG_MAX_DIST', '0.24'))
QDRANT_URL = os.environ.get("QDRANT_URL", "").strip().rstrip("/")
QDRANT_API_KEY = os.environ.get("QDRANT_API_KEY", "").strip()
REDIS_URL = os.environ.get("REDIS_URL", "").strip()
RAG_CACHE_NAMESPACE = "qadam:rag:v1"
LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'handlers': {'rag_usage': {'class': 'logging.FileHandler',
                             'filename': BASE_DIR / 'rag_usage.log', 'encoding': 'utf-8'}
                 if DEBUG else {'class': 'logging.StreamHandler'}},
    'loggers': {'store.rag': {'handlers': ['rag_usage'], 'level': 'INFO', 'propagate': False}},
}
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "index"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
