# ПУТЬ: core/admin_throttle.py
# КОНТЕКСТ: брутфорс логина админ-панели. Django по умолчанию не
# ограничивает неудачные попытки входа, а nginx не знает приватный путь
# панели (ADMIN_URL_PATH) — считаем попытки сами в кэше ratelimit,
# тем же способом, что и лимит лид-формы.

import logging

from django.conf import settings
from django.core.cache import caches
from django.http import HttpRequest, HttpResponse

from core.ratelimit_keys import client_ip

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 300
MAX_ATTEMPTS_PER_WINDOW = 10


class AdminLoginThrottleMiddleware:
    """Лимит POST на логин админки: 10 попыток за 5 минут на IP.
    Людям хватает с запасом, перебор паролей замедляется в разы."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        admin_prefix = '/' + settings.ADMIN_URL_PATH.strip('/')
        if request.method == 'POST' and request.path == admin_prefix + '/login/':
            cache = caches['ratelimit']
            # как и в лимите лид-формы: за nginx реальный IP берём из X-Forwarded-For
            key = 'admin-login-throttle:' + str(client_ip(None, request))
            try:
                attempts = cache.incr(key)
            except ValueError:
                cache.add(key, 1, WINDOW_SECONDS)
                attempts = 1
            if attempts > MAX_ATTEMPTS_PER_WINDOW:
                logger.warning('Admin login throttled for %s', client_ip(None, request))
                return HttpResponse(
                    'Слишком много попыток входа. Подождите несколько минут.',
                    status=429,
                )
        return self.get_response(request)
