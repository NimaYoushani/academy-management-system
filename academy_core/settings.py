"""
Django settings for academy_core project — سامانه هوشمند مدیریت آموزشگاه برنامه‌نویسی
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Local defaults only. On a real server set these environment variables.
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'django-insecure-local-development-only')

DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',

    # Local apps — core first (holds shared abstract models used by the others)
    'core',
    'accounts',
    'students',
    'courses',
    'evaluations',
    'classes',
    'attendance',
    'equipment',
    'dashboard',
    'mentor_panel',
    'teacher_panel',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.AuditLogMiddleware',
]

ROOT_URLCONF = 'academy_core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'builtins': [
                'core.templatetags.jalali_tags',
            ],
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.school_settings',
                'core.context_processors.notifications',
                'core.context_processors.draft_counts',
            ],
        },
    },
]

WSGI_APPLICATION = 'academy_core.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 6}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
]

LANGUAGE_CODE = 'fa'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# whitenoise: چون این هاست cPanel امکان نگاشت جدا برای فایل‌های استاتیک نداشت،
# خود جنگو با فشرده‌سازی و کش مناسب این فایل‌ها رو مستقیم سرو می‌کنه.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'dashboard:index'
LOGOUT_REDIRECT_URL = 'accounts:login'

SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_AGE = 60 * 60 * 8  # 8 hours

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'db_errors': {
            'level': 'ERROR',
            'class': 'core.log_handler.DatabaseErrorHandler',
        },
    },
    'loggers': {
        'django.request': {
            'handlers': ['db_errors'],
            'level': 'ERROR',
            'propagate': True,
        },
    },
}

# ---- اعلان‌های فوری مرورگر (Web Push / PWA) --------------------------------
# کلیدهای VAPID یک‌بار برای این پروژه تولید شده‌اند (شبیه یک کلید امضای سرور،
# نیازی به هیچ سرویس/حساب خارجی برای ساخته‌شدن ندارند). این کلیدها هویت سرور
# را برای سرویس‌های push (مثل FCM در کروم) مشخص می‌کنند.
VAPID_PRIVATE_KEY_PATH = str(BASE_DIR / 'vapid_private_key.pem')
_vapid_public_file = BASE_DIR / 'vapid_public_key.txt'
# Web Push stays off until you generate your own keys (see README).
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY') or (
    _vapid_public_file.read_text().strip() if _vapid_public_file.exists() else '')
VAPID_CLAIMS_EMAIL = os.environ.get('VAPID_CLAIMS_EMAIL', 'admin@example.com')  # قبل از دیپلوی نهایی با ایمیل واقعی جایگزین شود
