# ПУТЬ: core/outreach.py
# КОНТЕКСТ: доставка лиду deep-link бота (opt-in): ссылка в письме
# подтверждения и кнопка в success-попапе, плюс атрибуция заказов.
# Бот не может писать первым, поэтому канал всегда opt-in.

import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import EmailValidator
from django.http import HttpRequest
from django.utils import translation
from django.utils.translation import gettext as _

from core.models import Lead
from core.telegram import _esc, send_telegram
from core.utils import admin_path
from orders.models import Order

logger = logging.getLogger(__name__)


def build_telegram_url(lead: Lead) -> str:
    """Ссылка t.me/<bot>?start=<token>. Пустая строка, если имя бота не
    задано в .env — тогда попап не показывает кнопку вовсе."""
    username = getattr(settings, 'TELEGRAM_BOT_USERNAME', '')
    if not username or not lead.tg_token:
        return ''
    return f'https://t.me/{username}?start={lead.tg_token}'


def send_lead_optin_email(lead: Lead) -> None:
    """Письмо-подтверждение лиду на языке его заявки + ссылка на бота.
    fail_silently: подтверждение не должно ломать приём заявки."""
    if not lead.email:
        return
    try:
        EmailValidator()(lead.email)
    except DjangoValidationError:
        return
    url = build_telegram_url(lead)
    # Тексты зависят от языка лида, а не от языка текущего запроса
    with translation.override(lead.language):
        subject = _('Thank you for your inquiry - Gold Clean')
        lines = [
            f"{_('Dear')} {lead.name},",
            '',
            _('Thank you for contacting Gold Clean!'),
            '',
            _('We have received your inquiry and will contact you shortly.'),
        ]
        if url:
            lines += [
                '',
                _('Want a faster reply? Continue in Telegram:'),
                url,
            ]
        lines += [
            '',
            _('Best regards,'),
            'Gold Clean Team',
            '+48 781 628 269',
        ]
    sent = send_mail(
        subject=subject,
        message='\n'.join(lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lead.email],
        fail_silently=True,
    )
    if not sent:
        # fail_silently прячет даже падение SMTP — без лога сбой невидим
        logger.warning('Лид %s: письмо подтверждения на %s не ушло (SMTP?)',
                       lead.pk, lead.email)


def maybe_send_instagram_optin_email(lead: Lead) -> None:
    """Письмо лидам из Instagram-синка: выключается флагом TG_LEAD_EMAIL_ENABLED,
    чтобы владелец мог остановить рассылку без деплоя."""
    if not getattr(settings, 'TG_LEAD_EMAIL_ENABLED', True):
        return
    send_lead_optin_email(lead)


def link_order_to_lead(order: Order, request: HttpRequest) -> None:
    """Заказ из калькулятора по ссылке бота (?lead=<токен>) отмечает карточку
    своего лида: статус «заказал», сумма и заметка в рабочий чат. Атрибуция
    best-effort: без лида в сессии молча ничего не делаем; повторный заказ
    того же клиента обновляет сумму (последний заказ выигрывает)."""
    lead_id = request.session.get('lead_id')
    if not lead_id:
        return
    lead = Lead.objects.filter(pk=lead_id).first()
    if lead is None:
        return
    lead.order_status = 'ordered'
    lead.order_amount = order.total_price
    lead.save(update_fields=['order_status', 'order_amount'])
    note = (
        '🛒 <b>Лид #' + str(lead.pk) + ' стал заказом #' + str(order.pk) + '</b>\n\n'
        '👤 ' + _esc(lead.name or '-') + '\n'
        '📞 ' + _esc(lead.phone or '-') + '\n'
        '💰 Сумма: ' + '{:.0f}'.format(float(order.total_price or 0)) + ' zł\n\n'
        '👉 <a href="https://goldclean2026.pl'
        + admin_path(f'orders/order/{order.pk}/change/') + '">Открыть заказ</a>'
    )
    send_telegram(note)
