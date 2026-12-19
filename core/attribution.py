"""Захват рекламных меток (UTM/gclid) из URL и перенос их в лид/заказ."""

from collections.abc import Callable, Mapping
from typing import Any

from django.http import HttpRequest, HttpResponse

ATTRIBUTION_FIELDS = ('utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'gclid')
SESSION_KEY = 'ad_attribution'
MAX_LEN = 255


def capture_attribution(request: HttpRequest) -> None:
    params: dict[str, str] = {}
    for field in ATTRIBUTION_FIELDS:
        raw = request.GET.get(field)
        if raw:
            value = str(raw).strip()[:MAX_LEN]
            if value:
                params[field] = value
    if not params:
        return
    existing = request.session.get(SESSION_KEY)
    data: dict[str, str] = dict(existing) if isinstance(existing, Mapping) else {}
    data.update(params)
    request.session[SESSION_KEY] = data


def attribution_for_request(request: HttpRequest) -> dict[str, str]:
    data = request.session.get(SESSION_KEY)
    if not isinstance(data, Mapping):
        return {}
    return {field: str(data.get(field, ''))[:MAX_LEN] for field in ATTRIBUTION_FIELDS}


def apply_attribution(instance: Any, request: HttpRequest) -> list[str]:
    """Пишет метки в поля модели; возвращает имена изменённых полей."""
    data = attribution_for_request(request)
    updated: list[str] = []
    for field in ATTRIBUTION_FIELDS:
        value = data.get(field, '')
        if value and hasattr(instance, field):
            setattr(instance, field, value)
            updated.append(field)
    return updated


class AttributionMiddleware:
    """Любой GET с ?utm_* / ?gclid сохраняет метки в сессии."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.method == 'GET':
            capture_attribution(request)
        return self.get_response(request)
