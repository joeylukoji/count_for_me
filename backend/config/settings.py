import os
import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("SECRET_KEY", "dev")
DEBUG = True
ALLOWED_HOSTS = ["*"]
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
                  "django.contrib.admin", "django.contrib.messages", "django.contrib.staticfiles",
                  "rest_framework", "rest_framework.authtoken", "corsheaders",
                  "accounts", "farms", "missions", "analytics", "reports"]
MIDDLEWARE = ["corsheaders.middleware.CorsMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
              "django.contrib.messages.middleware.MessageMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.contrib.auth.context_processors.auth",
                                                 "django.contrib.messages.context_processors.messages",
                                                 "django.template.context_processors.request"]}}]
# SQLite par défaut ; PostgreSQL/PostGIS via DATABASE_* en production
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
if os.getenv("DB_NAME"):
    DATABASES["default"] = {"ENGINE": "django.db.backends.postgresql", "NAME": os.getenv("DB_NAME"),
                            "USER": os.getenv("DB_USER"), "PASSWORD": os.getenv("DB_PASSWORD"),
                            "HOST": os.getenv("DB_HOST", "db")}
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
STATIC_URL = "/static/"
CORS_ALLOW_ALL_ORIGINS = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 50 * 1024 ** 2
PUBLIC_WEB_URL = os.getenv("PUBLIC_WEB_URL", "http://localhost:5173")  # lien des QR codes de certificat
if "test" in sys.argv:  # tests rapides et hors ligne : ré-identification couleur
    os.environ.setdefault("CFM_REID", "hsv")
