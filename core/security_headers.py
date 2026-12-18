"""Заголовки безопасности, которых нет в Django из коробки."""

from django.conf import settings

# Камера/микрофон/Payment Request не используются; геолокация разрешена
# только самому сайту (кнопка «использовать моё местоположение» на 3D-карте).
PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=(self), payment=()'

# Прагматичный CSP: inline-скрипты и стили в шаблонах пока нужны,
# поэтому основной эффект — запрет сторонних источников.
# 'wasm-unsafe-eval' разрешает только WebAssembly — его использует
# meshopt-декодер 3D-сцен (Firefox заметил это в report-only режиме).
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' "
    "https://cdn.jsdelivr.net https://www.googletagmanager.com "
    "https://www.google-analytics.com; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: https:; "
    "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "connect-src 'self' https://www.googletagmanager.com https://www.google-analytics.com "
    "https://analytics.google.com; "
    "frame-src https://www.googletagmanager.com; "
    "form-action 'self'; "
    "base-uri 'self'; "
    "object-src 'none'; "
    "report-uri /csp-report/"
)


class SecurityHeadersMiddleware:
    """Permissions-Policy всегда; CSP — сначала report-only (CSP_ENFORCE=False)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault('Permissions-Policy', PERMISSIONS_POLICY)
        if settings.CSP_ENFORCE:
            response.headers.setdefault('Content-Security-Policy', CSP)
        else:
            response.headers.setdefault('Content-Security-Policy-Report-Only', CSP)
        return response
