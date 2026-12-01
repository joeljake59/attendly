from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "change-me-this-is-only-for-learning"
DEBUG = True
ALLOWED_HOSTS = []

INSTALLED_APPS = [
    "django.contrib.admin",          # built-in admin site: edit any table (limits, term systems, staff list ...)
    "django.contrib.auth",           # users, passwords, groups  <-- authentication
    "django.contrib.contenttypes",   # required by auth
    "django.contrib.sessions",       # remembers who is logged in
    "django.contrib.messages",       # one-time messages like "Welcome!"
    "django.contrib.staticfiles",
    "core",                      # our app
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",   # protects our POST forms
    "django.contrib.auth.middleware.AuthenticationMiddleware",   # adds request.user
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "attendly_project.urls"

# Tell Django where the HTML templates folder is
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",        # gives templates {{ user }}
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.role",                       # gives templates {{ role }}, {{ is_admin }} ...
                "core.context_processors.theme",                      # gives templates {{ theme }} (from a cookie)
            ],
        },
    },
]

WSGI_APPLICATION = "attendly_project.wsgi.application"

# The database: a single file called db.sqlite3 (created when you run migrate)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Tell Django where the CSS / JS / images folder is
# Times (e.g. when an issue was sent) are shown in this time zone. Change it to yours if needed.
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------- Authentication settings ----------------
LOGIN_URL = "login"                 # where @login_required sends visitors who are not logged in
LOGIN_REDIRECT_URL = "home"         # where to go after a successful login
LOGOUT_REDIRECT_URL = "login"       # where to go after logout
