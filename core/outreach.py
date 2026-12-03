# ПУТЬ: core/outreach.py
# КОНТЕКСТ: доставка лиду deep-link бота (opt-in): ссылка в письме
# подтверждения и кнопка в success-попапе. Бот не может писать первым.

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import EmailValidator
from django.utils import translation
from django.utils.translation import gettext as _

from core.models import Lead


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
    send_mail(
        subject=subject,
        message='\n'.join(lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[lead.email],
        fail_silently=True,
    )


def maybe_send_instagram_optin_email(lead: Lead) -> None:
    """Письмо лидам из Instagram-синка: выключается флагом TG_LEAD_EMAIL_ENABLED,
    чтобы владелец мог остановить рассылку без деплоя."""
    if not getattr(settings, 'TG_LEAD_EMAIL_ENABLED', True):
        return
    send_lead_optin_email(lead)
