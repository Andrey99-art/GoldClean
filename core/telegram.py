"""
Утилита для отправки уведомлений в Telegram.
"""
from html import escape
from typing import TYPE_CHECKING, NamedTuple

import requests
import logging
from django.conf import settings

from core.utils import admin_path

if TYPE_CHECKING:
    from core.models import Lead

logger = logging.getLogger(__name__)


class DeliveryResult(NamedTuple):
    """Итог доставки в один чат: sync_leads печатает неудачи в cron-лог —
    молчаливая потеря уведомлений уже стоила 4 дня лидов (13-16.12.2026)."""
    chat_id: int | str
    ok: bool
    status_code: int  # 0 = ошибка транспорта, HTTP-кода не было
    description: str


def _esc(value: object) -> str:
    """Экранирование пользовательских данных: parse_mode='HTML' иначе позволяет инъекцию тегов."""
    return escape(str(value or ''), quote=False)


def _response_description(response: requests.Response) -> str:
    """Короткое описание ошибки Telegram: description из JSON ответа,
    иначе обрезок text (например, страница прокси вместо JSON)."""
    try:
        description = response.json().get('description', '')
    except Exception:
        description = ''
    return description or (response.text or '')[:120]


def send_telegram(message: str, parse_mode: str = 'HTML') -> list[DeliveryResult]:
    """Отправляет сообщение во все чаты из TELEGRAM_CHAT_IDS.

    Возвращает сводку доставки по каждому чату; существующие вызовы
    игнорируют результат — изменение чисто добавочное."""
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    chat_ids = getattr(settings, 'TELEGRAM_CHAT_IDS', [])

    if not token or not chat_ids:
        logger.warning('Telegram not configured')
        return []

    url = f'https://api.telegram.org/bot{token}/sendMessage'
    results: list[DeliveryResult] = []

    for chat_id in chat_ids:
        try:
            response = requests.post(url, data={
                'chat_id': chat_id,
                'text': message,
                'parse_mode': parse_mode,
            }, timeout=10)
            if not response.ok:
                logger.error(f'Telegram error: {response.text}')
                results.append(DeliveryResult(
                    chat_id, False, response.status_code, _response_description(response)))
            else:
                results.append(DeliveryResult(chat_id, True, response.status_code, ''))
        except requests.RequestException as e:
            # str(e) содержит URL с токеном — наружу только тип исключения
            logger.error(f'Telegram send failed: {type(e).__name__}')
            results.append(DeliveryResult(chat_id, False, 0, type(e).__name__))
        except Exception as e:
            logger.error(f'Telegram send failed: {e}')
            results.append(DeliveryResult(chat_id, False, 0, f'{type(e).__name__}: {e}'))
    return results


def check_telegram_token() -> tuple[bool, str]:
    """Жив ли токен бота (getMe). Мёртвый токен не должен глотать
    уведомления молча (инцидент 13-16.12.2026: токен отозван в BotFather).

    Возвращает (ok, причина): причина короткая и без токена —
    её печатает sync_leads в cron-лог."""
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        return False, 'TELEGRAM_BOT_TOKEN пуст'
    url = f'https://api.telegram.org/bot{token}/getMe'
    try:
        response = requests.get(url, timeout=10)
    except requests.RequestException as e:
        # str(e) содержит URL с токеном — наружу только тип исключения
        return False, type(e).__name__
    except Exception as e:
        return False, f'{type(e).__name__}: {e}'
    if not response.ok:
        return False, f'{response.status_code} {_response_description(response)}'.strip()
    try:
        username = response.json().get('result', {}).get('username', '')
    except Exception:
        username = ''
    if username:
        return True, f'@{username}'
    return True, 'ok'


def notify_new_lead(lead: 'Lead') -> list[DeliveryResult]:
    """Уведомление о новом лиде из Instagram."""
    msg = '\U0001f195 <b>Новый лид!</b>\n\n'
    msg += '\U0001f464 ' + _esc(lead.name or '-') + '\n'
    msg += '\U0001f4de ' + _esc(lead.phone or '-') + '\n'
    msg += '\U0001f4e7 ' + _esc(lead.email or '-') + '\n'
    msg += '\U0001f9f9 ' + _esc(lead.service_name or '-') + '\n'
    msg += '\U0001f4e2 ' + lead.get_source_display() + '\n'
    if lead.lead_received_at:
        msg += '\U0001f4c5 ' + lead.lead_received_at.strftime('%d.%m.%Y %H:%M') + '\n'
    msg += '\n\U0001f449 <a href="https://goldclean2026.pl' + admin_path('core/lead/' + str(lead.pk) + '/change/') + '">Открыть в CRM</a>'
    return send_telegram(msg)


def notify_website_lead(name: str, phone: str, email: str, message: str = '') -> list[DeliveryResult]:
    """Уведомление о заявке с pop-up формы сайта."""
    msg = '\U0001f4e9 <b>Заявка с сайта!</b>\n\n'
    msg += '\U0001f464 <b>Имя:</b> ' + _esc(name) + '\n'
    msg += '\U0001f4de <b>Телефон:</b> ' + _esc(phone) + '\n'
    msg += '\U0001f4e7 <b>Email:</b> ' + _esc(email) + '\n'
    if message:
        msg += '\U0001f4ac <b>Сообщение:</b>\n' + _esc(message) + '\n'
    msg += '\n\U0001f310 <i>Источник: pop-up форма на сайте goldclean2026.pl</i>'
    return send_telegram(msg)


def notify_new_order(order):
    """Уведомление о новом заказе."""
    payment_icons = {'cash': '\U0001f4b5 Наличные', 'card': '\U0001f4b3 Карта (BLIK)'}
    payment = payment_icons.get(order.payment_method, order.payment_method or '-')
    
    freq_map = {'one_time': 'Разовая', 'weekly': 'Еженедельно', 'bi_weekly': 'Раз в 2 недели', 'monthly': 'Ежемесячно'}
    frequency = freq_map.get(order.frequency, order.frequency or 'Разовая')
    
    additional = ''
    if order.additional_services_details:
        try:
            services = order.additional_services_details
            if isinstance(services, list) and services:
                names = [s.get('name', '') for s in services if s.get('name')]
                if names:
                    additional = ', '.join(names)
        except Exception:
            pass
    
    msg = '\U0001f4e6 <b>Новый заказ!</b>\n\n'
    msg += '\U0001f464 <b>Клиент:</b> ' + _esc(order.customer_name or '-') + '\n'
    msg += '\U0001f4de <b>Телефон:</b> ' + _esc(order.customer_phone or '-') + '\n'
    msg += '\U0001f4e7 <b>Email:</b> ' + _esc(order.customer_email or '-') + '\n\n'
    
    msg += '\U0001f9f9 <b>Услуга:</b> ' + str(order.service or '-') + '\n'
    rooms = str(order.rooms_count) if order.rooms_count else '-'
    baths = str(order.bathrooms_count) if order.bathrooms_count else '-'
    msg += '\U0001f3e0 <b>Комнат:</b> ' + rooms + ' | <b>Санузлов:</b> ' + baths + '\n'
    if order.sqm:
        msg += '\U0001f4cf <b>Площадь:</b> ' + str(order.sqm) + ' m2\n'
    if order.window_count:
        msg += '\U0001fa9f <b>Окон:</b> ' + str(order.window_count) + '\n'
    if additional:
        msg += '\u2795 <b>Доп. услуги:</b> ' + additional + '\n'
    if order.bring_vacuum_cleaner:
        msg += '\U0001f9f9 Пылесос: нужен\n'
    if order.is_private_house:
        msg += '\U0001f3e1 Тип: Частный дом\n'
    if order.has_animals:
        msg += '\U0001f43e Животные: есть\n'
    msg += '\U0001f504 <b>Частота:</b> ' + frequency + '\n\n'
    
    if order.cleaning_date:
        msg += '\U0001f4c5 <b>Дата:</b> ' + order.cleaning_date.strftime('%d.%m.%Y') + '\n'
    if order.cleaning_time:
        msg += '\u23f0 <b>Время:</b> ' + order.cleaning_time.strftime('%H:%M') + '\n'
    if order.estimated_duration_minutes:
        hours = order.estimated_duration_minutes // 60
        mins = order.estimated_duration_minutes % 60
        msg += '\u23f1 <b>Длительность:</b> ' + str(hours) + 'ч ' + str(mins) + 'мин\n'
    msg += '\n'
    
    addr = _esc(order.city or '') + ', ' + _esc(order.street) + ' ' + _esc(order.building_number)
    if order.apartment_number:
        addr += ', кв. ' + _esc(order.apartment_number)
    if order.floor:
        addr += ', эт. ' + _esc(order.floor)
    msg += '\U0001f4cd <b>Адрес:</b> ' + addr + '\n'
    if order.intercom_code:
        msg += '\U0001f511 <b>Домофон:</b> ' + _esc(order.intercom_code) + '\n'
    if order.comments:
        msg += '\U0001f4ac <b>Комментарий:</b> ' + _esc(order.comments) + '\n'
    msg += '\n'
    
    msg += '\U0001f4b0 <b>Сумма:</b> ' + '{:.0f}'.format(float(order.total_price or 0)) + ' zl\n'
    msg += payment + '\n\n'
    msg += '\U0001f449 <a href="https://goldclean2026.pl' + admin_path('orders/order/' + str(order.pk) + '/change/') + '">Открыть в CRM</a>'

    send_telegram(msg)


def notify_order_status(order):
    """Уведомление об изменении статуса заказа."""
    status_icons = {
        'new': '\U0001f195', 'pending': '\u23f3',
        'in_progress': '\U0001f504', 'confirmed': '\u2705',
        'completed': '\u2705', 'canceled': '\u274c',
    }
    icon = status_icons.get(order.status, '\U0001f4cb')
    msg = icon + ' <b>Статус заказа #' + str(order.pk) + ' изменён</b>\n\n'
    msg += '\U0001f464 ' + _esc(order.customer_name or '-') + '\n'
    msg += '\U0001f4ca ' + order.get_status_display() + '\n'
    msg += '\U0001f9f9 ' + str(order.service or '-') + '\n'
    if order.cleaning_date:
        msg += '\U0001f4c5 ' + order.cleaning_date.strftime('%d.%m.%Y') + '\n'
    msg += '\n\U0001f449 <a href="https://goldclean2026.pl' + admin_path('orders/order/' + str(order.pk) + '/change/') + '">Открыть</a>'
    send_telegram(msg)
