import environ

from .base import *

env = environ.Env()
# Read .env if present (not required in Docker — env vars come from docker-compose)
env_file = BASE_DIR / '.env'
if env_file.exists():
    environ.Env.read_env(env_file)

DEBUG = False

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'activity.context.ActivityActorMiddleware',
]

STORAGES = {
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
}

SECRET_KEY = env('SECRET_KEY')

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['localhost'])
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('POSTGRES_DB'),
        'USER': env('POSTGRES_USER'),
        'PASSWORD': env('POSTGRES_PASSWORD'),
        'HOST': env('POSTGRES_SERVER'),
        'PORT': env('POSTGRES_PORT', default='5432'),
    }
}

# Email — defaults to console if SMTP vars not provided
if env('EMAIL_HOST', default=None):
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = env('EMAIL_HOST')
    EMAIL_PORT = env.int('EMAIL_PORT', default=587)
    EMAIL_USE_SSL = env.bool('EMAIL_USE_SSL', default=False)
    EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=not env.bool('EMAIL_USE_SSL', default=False))
    EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
    EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
    EMAIL_TIMEOUT = env.int('EMAIL_TIMEOUT', default=10)
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Override wedding-specific settings from environment
BRIDE_AND_GROOM = env('BRIDE_AND_GROOM', default=BRIDE_AND_GROOM)
WEDDING_WEBSITE_URL = env('WEDDING_WEBSITE_URL', default=WEDDING_WEBSITE_URL)
DEFAULT_WEDDING_EMAIL = env('DEFAULT_WEDDING_EMAIL', default=DEFAULT_WEDDING_EMAIL)
WEDDING_CC_LIST = env.list('WEDDING_CC_LIST', default=WEDDING_CC_LIST)

DEFAULT_WEDDING_FROM_EMAIL = f'{BRIDE_AND_GROOM} <{DEFAULT_WEDDING_EMAIL}>'
DEFAULT_WEDDING_TEST_EMAIL = DEFAULT_WEDDING_FROM_EMAIL
DEFAULT_WEDDING_REPLY_EMAIL = DEFAULT_WEDDING_EMAIL

REGISTRY_URL = env('REGISTRY_URL', default=REGISTRY_URL)
WEDDINGSHARE_URL = env('WEDDINGSHARE_URL', default=WEDDINGSHARE_URL)

GOOGLE_PLACES_API_KEY = env('GOOGLE_PLACES_API_KEY', default='')
GOOGLE_CREDENTIALS_FILE = env('GOOGLE_CREDENTIALS_FILE', default='')
GOOGLE_SPREADSHEET_TITLE = env('GOOGLE_SPREADSHEET_TITLE', default=GOOGLE_SPREADSHEET_TITLE)

TODO_PROVIDER = env('TODO_PROVIDER', default='todoist')

TICKTICK_CLIENT_ID = env('TICKTICK_CLIENT_ID', default='')
TICKTICK_CLIENT_SECRET = env('TICKTICK_CLIENT_SECRET', default='')
TICKTICK_USERNAME = env('TICKTICK_USERNAME', default='')
TICKTICK_PASSWORD = env('TICKTICK_PASSWORD', default='')
TICKTICK_PROJECT_NAME = env('TICKTICK_PROJECT_NAME', default='Wedding')
TICKTICK_DRAKE_ASSIGNEE = env('TICKTICK_DRAKE_ASSIGNEE', default='')
TICKTICK_SHAWNA_ASSIGNEE = env('TICKTICK_SHAWNA_ASSIGNEE', default='')

TODOIST_API_TOKEN = env('TODOIST_API_TOKEN', default='')
TODOIST_PROJECT_NAME = env('TODOIST_PROJECT_NAME', default='Wedding')
TODOIST_DRAKE_ASSIGNEE = env('TODOIST_DRAKE_ASSIGNEE', default='')
TODOIST_SHAWNA_ASSIGNEE = env('TODOIST_SHAWNA_ASSIGNEE', default='')

# Pinterest (Idea Board import)
PINTEREST_CLIENT_ID = env('PINTEREST_CLIENT_ID', default='')
PINTEREST_CLIENT_SECRET = env('PINTEREST_CLIENT_SECRET', default='')
PINTEREST_REDIRECT_URI = env('PINTEREST_REDIRECT_URI', default=PINTEREST_REDIRECT_URI)
PINTEREST_BOARD_ID = env('PINTEREST_BOARD_ID', default='')
# The token file is rewritten on every refresh, so it must live on the
# persisted data volume (mounted at /app/data in docker-compose) to survive
# container recreation.
PINTEREST_TOKEN_PATH = env('PINTEREST_TOKEN_PATH', default=str(BASE_DIR / 'data' / '.pinterest-token'))

# Single sign-on (Authelia + lldap)
SSO_ENABLED = env.bool('SSO_ENABLED', default=False)
SSO_SITE_URL = env('SSO_SITE_URL', default=SSO_SITE_URL)
AUTHELIA_INTERNAL_URL = env('AUTHELIA_INTERNAL_URL', default=AUTHELIA_INTERNAL_URL)
AUTHELIA_AUTHZ_PATH = env('AUTHELIA_AUTHZ_PATH', default=AUTHELIA_AUTHZ_PATH)
AUTHELIA_PUBLIC_URL = env('AUTHELIA_PUBLIC_URL', default=AUTHELIA_PUBLIC_URL)
AUTHELIA_SESSION_COOKIE = env('AUTHELIA_SESSION_COOKIE', default=AUTHELIA_SESSION_COOKIE)
SSO_ALLOWED_GROUPS = env.list('SSO_ALLOWED_GROUPS', default=SSO_ALLOWED_GROUPS)
SSO_SUPERUSER_GROUPS = env.list('SSO_SUPERUSER_GROUPS', default=SSO_SUPERUSER_GROUPS)
SSO_SESSION_AGE = env.int('SSO_SESSION_AGE', default=SSO_SESSION_AGE)
PASSWORD_LOGIN_ENABLED = env.bool('PASSWORD_LOGIN_ENABLED', default=not SSO_ENABLED)
if SSO_ENABLED:
    LOGIN_URL = '/sso/login/'
