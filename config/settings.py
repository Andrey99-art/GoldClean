# File: config/settings.py

import os
import re
import sys
from decimal import Decimal
from pathlib import Path
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get('SECRET_KEY')

DEBUG = os.environ.get('DEBUG', 'False') == 'True'
# Хосты и доверенные origin — из .env; туннели и IP добавляются только при DEBUG,
# чтобы прод не доверял ngrok/loca.lt и сырому IP
ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]

if DEBUG:
    ALLOWED_HOSTS += ['217.154.149.215', '.ngrok-free.app']
    CSRF_TRUSTED_ORIGINS += [
        'http://217.154.149.215',
        'https://217.154.149.215',
        'https://*.ngrok-free.app',
        'https://*.loca.lt',
        'http://*.loca.lt',
    ]

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Доверенные прокси (nginx/реверс-прокси): только от них принимаем X-Forwarded-For
TRUSTED_PROXY_NETWORKS = [
    net.strip() for net in os.environ.get(
        'TRUSTED_PROXY_NETWORKS',
        '127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16',
    ).split(',') if net.strip()
]

# CSP сначала в режиме отчётов; после чистых логов выставить CSP_ENFORCE=True
CSP_ENFORCE = os.environ.get('CSP_ENFORCE', 'False') == 'True'

# Тестовый раннер выставляет DEBUG=False уже после импорта настроек,
# поэтому HTTPS-редирект отключаем по argv, иначе тестовый клиент получает 301
TESTING = 'test' in sys.argv

if not DEBUG and not TESTING:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # preload не включаем: отправка в hstspreload.org практически необратима
    SECURE_HSTS_PRELOAD = False
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

INSTALLED_APPS = [
    'modeltranslation',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.sitemaps',

    # Сторонние приложения
    'solo',
    'config.apps.DjangoApschedulerConfig',

    # Наши приложения
    'core.apps.CoreConfig',
    'accounts.apps.AccountsConfig',
    'products.apps.ProductsConfig',
    'orders.apps.OrdersConfig',
    'gallery.apps.GalleryConfig',
    'reviews.apps.ReviewsConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'core.security_headers.SecurityHeadersMiddleware',
    # брутфорс логина админки: Django сам не ограничивает попытки
    'core.admin_throttle.AdminLoginThrottleMiddleware',
    "whitenoise.middleware.WhiteNoiseMiddleware",
    'django.contrib.sessions.middleware.SessionMiddleware',
    'core.attribution.AttributionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

SITE_ID = 1

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.i18n',
               # 'core.context_processors.site_configuration',
                'core.context_processors.site_settings',
                'core.context_processors.promo_banner',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': os.environ.get('DB_ENGINE', 'django.db.backends.sqlite3'),
        'NAME': os.environ.get('DB_NAME', BASE_DIR / 'db.sqlite3'),
        'USER': os.environ.get('DB_USER', ''),
        'PASSWORD': os.environ.get('DB_PASSWORD', ''),
        'HOST': os.environ.get('DB_HOST', ''),
        'PORT': os.environ.get('DB_PORT', ''),
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',},
]

# --- ЯЗЫКОВЫЕ НАСТРОЙКИ ---
LANGUAGE_CODE = 'pl'
LANGUAGES = [
    ('pl', _('Polish')),
    ('en', _('English')),
    ('ru', _('Russian')),
    ('uk', _('Ukrainian')),
]
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, 'static'),
]
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
# Манифест с хешами только в prod: в DEBUG whitenoise отдаёт файлы напрямую
STATICFILES_STORAGE = (
    "whitenoise.storage.CompressedStaticFilesStorage" if DEBUG
    else "whitenoise.storage.CompressedManifestStaticFilesStorage"
)
WHITENOISE_AUTOREFRESH = DEBUG
# В prod имена статики хешированы манифестом — можно кешировать на год.
# В DEBUG 0, чтобы правки CSS/JS подхватывались сразу.
WHITENOISE_MAX_AGE = 0 if DEBUG else 31536000

# Лимитер живёт в БД: LocMem у каждого gunicorn-воркера свой,
# и лимит «5/мин» превращался бы в «15/мин» при трёх воркерах
CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
    'ratelimit': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'ratelimit_cache',
        'TIMEOUT': 3600,
    },
}
RATELIMIT_CACHE = 'ratelimit'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOCALE_PATHS = [
    os.path.join(BASE_DIR, 'locale'),
]

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

LOGOUT_REDIRECT_URL = '/'
LOGIN_REDIRECT_URL = '/'

# --- НАСТРОЙКИ ПОЧТЫ ---
# В разработке письма печатаются в консоль, чтобы тесты не отправляли реальную почту
EMAIL_BACKEND = (
    'django.core.mail.backends.console.EmailBackend' if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = 'goldclean2026@gmail.com' # Твоя почта
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD') # Пароль приложения из .env
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER
ADMIN_EMAIL = 'goldclean2026@gmail.com' # Куда приходят уведомления админу

# --- БИЗНЕС-ЛОГИКА И НАСТРОЙКИ ПЕРЕВОДА ---
VACUUM_CLEANER_PRICE = Decimal('28.00')
MODELTRANSLATION_REQUIRED_LANGUAGES = ('pl', 'en', 'ru', 'uk')

# =======================================================
#          ДОБАВЛЕННАЯ НАСТРОЙКА ДЛЯ АВТОПЕРЕВОДА
# =======================================================
# Указываем, какой язык является источником для автоперевода
MODELTRANSLATION_PRIMARY_LANGUAGE = 'pl'

STRIPE_PUBLISHABLE_KEY = os.environ.get('STRIPE_PUBLISHABLE_KEY')
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY')
STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET')
# === TELEGRAM BOT ===
# Токен только из .env: старое значение утекло в историю git и подлежит отзыву в BotFather
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_IDS = [
    int(chat_id) for chat_id in os.environ.get('TELEGRAM_CHAT_IDS', '').split(',')
    if chat_id.strip()
]
# === TELEGRAM-БОТ ЛИДОВ (opt-in через deep-link) ===
TELEGRAM_BOT_USERNAME = os.environ.get('TELEGRAM_BOT_USERNAME', '')
# Сверка заголовка X-Telegram-Bot-Api-Secret-Token на /telegram/webhook/;
# без значения webhook отвечает 503 и ничего не обрабатывает
TELEGRAM_WEBHOOK_SECRET = os.environ.get('TELEGRAM_WEBHOOK_SECRET', '')
# Письмо с Telegram-ссылкой лидам из Instagram-синка; 0 отключает
TG_LEAD_EMAIL_ENABLED = os.environ.get('TG_LEAD_EMAIL_ENABLED', '1') == '1'

# === АДМИН-ПАНЕЛЬ ===
# Приватный путь панели из .env: на проде отличен от стандартного /admin/,
# локально живёт на дефолте. Значение — только серверное окружение, не репозиторий.


def _sanitize_admin_path(raw: str) -> str:
    """Символы вне URL-пути не должны молча делать панель недостижимой:
    '#' — фрагмент (браузер не отправит его серверу), '?', '&', '%' и
    пробелы ломают путь. Заменяем всё небезопасное на дефис, висячие
    дефисы с концов убираем."""
    return re.sub(r'[^A-Za-z0-9._-]', '-', raw).strip('/-') or 'admin'


ADMIN_URL_PATH = _sanitize_admin_path(os.environ.get('ADMIN_URL_PATH', 'admin'))

# === ИИ-АВТООТВЕТ ЛИДУ (длинный хвост сообщений) ===
# Выключено по умолчанию: включается вручную, когда ключ лежит в .env.
# Любой сбой/квота → бот молча отвечает умным дефолтом, бизнес не теряет.
TG_AI_REPLY_ENABLED = os.environ.get('TG_AI_REPLY_ENABLED', '0') == '1'
TG_AI_API_KEY = os.environ.get('TG_AI_API_KEY', '')
# имя модели можно сменить в .env без кода; 2026-12-05 Google закрыл
# gemini-2.5-flash для новых пользователей и указал замену
TG_AI_MODEL = os.environ.get('TG_AI_MODEL', 'gemini-3.5-flash-lite')
