# File: core/utils.py
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.http import HttpRequest
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _

logger = logging.getLogger(__name__)


def safe_referer(request: HttpRequest, fallback: str = 'index') -> str:
    """Редирект «назад» по Referer. Заголовок контролирует клиент
    (расширения/прокси/подделка), поэтому принимаем только внутренние
    адреса этого хоста; прочее уводит на fallback."""
    referer = request.META.get('HTTP_REFERER') or ''
    allowed = {request.get_host()}
    if referer and url_has_allowed_host_and_scheme(
        referer, allowed_hosts=allowed, require_https=request.is_secure()
    ):
        return referer
    return fallback


def admin_path(relative: str = '') -> str:
    """Относительный путь в админ-панель. ADMIN_URL_PATH задаётся в .env
    (на проде отличен от /admin/), поэтому все ссылки на панель — только
    через этот хелпер: переезд панели не должен ломать CRM-ссылки."""
    base = getattr(settings, 'ADMIN_URL_PATH', 'admin').strip('/')
    relative = (relative or '').strip().lstrip('/')
    return f'/{base}/{relative}' if relative else f'/{base}/'


def format_duration(total_minutes):
    if total_minutes is None or total_minutes < 1:
        return _("Not specified")
    hours = total_minutes // 60
    minutes = total_minutes % 60
    parts = []
    if hours > 0:
        if hours == 1: h_word = _('hour')
        elif 1 < hours < 5: h_word = _('hours_2_4')
        else: h_word = _('hours_5_plus')
        parts.append(f"{hours} {h_word}")
    if minutes > 0:
        parts.append(f"{minutes} {_('min')}")
    return " ".join(parts)

def send_gmail_message(subject, body, recipient_list):
    logger.info('send_gmail_message: recipients=%s', recipient_list)

    if not recipient_list:
        logger.error('send_gmail_message: no recipients')
        return False

    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipient_list,
            fail_silently=False,
        )
        logger.info('send_gmail_message: sent')
        return True
    except Exception:
        logger.exception('send_gmail_message failed')
        return False