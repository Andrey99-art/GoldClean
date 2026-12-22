# ПУТЬ: core/telegram_bot.py
# КОНТЕКСТ: Telegram-бот лидов (opt-in). Бот не может сам писать на телефон:
# лид открывает бота по deep-link t.me/<bot>?start=<token> (TELEGRAM_LEAD_BOT_PLAN.md).
# Живых вызовов Bot API в тестах нет — requests мокается.

import logging

import logging
import re

import requests
from django.conf import settings
from django.core.cache import caches
from django.utils import timezone, translation

from core.ai_reply import ai_reply
from core.models import BotFaq, Lead, SiteConfiguration
from core.telegram import _esc, send_telegram
from core.utils import admin_path
from products.models import Service

logger = logging.getLogger(__name__)

TG_TIMEOUT_SECONDS = 10
MAX_MESSAGE_LEN = 4096  # лимит Telegram на одно сообщение
MAX_BUTTON_TEXT = 60  # практический предел читаемости кнопки
# защита от зацикленного клиента; живой человек при активном тестировании
# легко превысил 30/мин — молчаливый сброс выглядел как «бот умер»
THROTTLE_LIMIT_PER_MINUTE = 60
FREQUENCY_KEYS = ('one_time', 'weekly', 'bi_weekly', 'monthly')

# Метки частоты для внутреннего уведомления (рабочий чат — русскоязычный)
FREQUENCY_LABELS_RU = {
    'one_time': 'Разовая',
    'weekly': 'Еженедельно',
    'bi_weekly': 'Раз в 2 недели',
    'monthly': 'Ежемесячно',
}

# Намерения ловим подстрокой: намеренно грубо — точный NLP не окупается,
# непокрытые случаи уводит дефолтный автоответ из SiteConfiguration.
KEYWORD_INTENTS = {
    'price': ('cena', 'koszt', 'price', 'cost', 'цена', 'стоимость', 'ціна', 'вартість'),
    'date': ('termin', 'kiedy', 'date', 'when', 'дата', 'когда', 'коли'),
    'hours': ('godzin', 'hours', 'open', 'czynne', 'часы', 'години'),
    # приветствие/благодарность: короткий ответ + возврат в воронку
    'greet': ('cześć', 'czesc', 'dzień dobry', 'dobry wieczór', 'witaj', 'hej',
              'hello', 'привет', 'здравств', 'добрый день', 'добрый вечер',
              'привіт', 'добрий день', 'спасиб', 'dziękuj', 'thank', 'дякую'),
}

# UX-строки бота по языкам. Приветствие и автоответ редактируются
# в SiteConfiguration, здесь только фиксированные элементы интерфейса.
COPY = {
    'pl': {
        # Иконки на заголовках шагов (🔁📞) и ✅ на финале — фирменный
        # приём, кнопки внутри шага оставляем чистыми
        'other': '💬 Inna usługa / pytanie',
        'frequency_question': '🔁 Jak często sprzątać?',
        'freq_one_time': 'Jednorazowo',
        'freq_weekly': 'Co tydzień',
        'freq_bi_weekly': 'Co 2 tygodnie',
        'freq_monthly': 'Raz w miesiącu',
        'freq_skip': 'Pomiń',
        'contact_question': '📞 Jak się z Tobą skontaktować?',
        'call_me': 'Proszę o telefon',
        'calculator': 'Kalkulator ceny',
        'write_text': 'Napiszę tutaj',
        'await_text': '💬 Świetnie — napisz swoją wiadomość tutaj.',
        'final': '✅ Dziękujemy! Skontaktujemy się wkrótce. Jeśli chcesz, od razu '
                 'oblicz cenę w kalkulatorze.',
        'invalid_token': 'Nie mogliśmy znaleźć Twojego zgłoszenia. Otwórz link '
                         'z formularza lub strony goldclean2026.pl.',
        'already_linked': 'Ten link jest już przypisany do innego czatu Telegram. '
                          'Zadzwoń: +48 781 628 269.',
        'price_reply': 'Dokładną cenę policzysz w naszym kalkulatorze — przycisk poniżej.',
        'price_from': 'Ceny startują od {price} zł.\n',
        'price_service': 'Usługa „{service}": ceny startują od {price} zł. '
                         'Dokładną kwotę policzy kalkulator — przycisk poniżej.',
        'greet_reply': 'Dzień dobry! W czym możemy pomóc? Wybierz usługę poniżej 👇',
        # кнопки-подсказки после нераспознанного сообщения
        'ask_price': '💰 Ceny',
        'ask_date': '📅 Termin',
        'ask_service': '🧹 Usługa',
        # навигация: шаг назад и возврат в начало воронки
        'back': '◀ Wstecz',
        'menu': '🏠 Menu',
        # open door: приветствие тем, кто пришёл без заявки (поиск/ссылка из био)
        'welcome': 'Dzień dobry, {name}! Tu Gold Clean — profesjonalne sprzątanie '
                   'w Warszawie. Wybierz usługę poniżej, a przygotujemy dokładną wycenę.',
        'ask_phone': '📞 Proszę zostawić swój numer telefonu — oddzwonimy. '
                     'Po prostu napisz go w wiadomości.',
        'slow_down': '✍️ Piszesz bardzo szybko! Odczekaj chwilę i napisz '
                     'ponownie — zaraz odpowiemy.',
        'date_reply': 'Dostępne terminy wybierzesz w kalkulatorze — przycisk poniżej. '
                      'Możesz też poprosić o telefon.',
        'hours_reply': 'Zadzwoń do nas: +48 781 628 269.',
    },
    'en': {
        'other': '💬 Other service / question',
        'frequency_question': '🔁 How often?',
        'freq_one_time': 'One time',
        'freq_weekly': 'Weekly',
        'freq_bi_weekly': 'Every 2 weeks',
        'freq_monthly': 'Monthly',
        'freq_skip': 'Skip',
        'contact_question': '📞 How should we contact you?',
        'call_me': 'Please call me',
        'calculator': 'Price calculator',
        'write_text': 'I will type here',
        'await_text': '💬 Great — type your message here.',
        'final': '✅ Thank you! We will contact you shortly. You can also calculate '
                 'the price right away.',
        'invalid_token': 'We could not find your request. Please open the link from '
                         'our website goldclean2026.pl.',
        'already_linked': 'This link is already linked to another Telegram chat. '
                          'Call us: +48 781 628 269.',
        'price_reply': 'You can calculate the exact price in our calculator — button below.',
        'price_from': 'Prices start from {price} zł.\n',
        'price_service': 'Service "{service}": prices start from {price} zł. '
                         'The exact total comes from the calculator — button below.',
        'greet_reply': 'Good afternoon! How can we help? Pick a service below 👇',
        'ask_price': '💰 Prices',
        'ask_date': '📅 Availability',
        'ask_service': '🧹 Service',
        'back': '◀ Back',
        'menu': '🏠 Menu',
        'welcome': 'Good afternoon, {name}! This is Gold Clean — professional '
                   'cleaning in Warsaw. Pick a service below and we will prepare '
                   'an exact quote.',
        'ask_phone': '📞 Please leave your phone number — we will call you back. '
                     'Just type it as a message.',
        'slow_down': '✍️ You are typing very fast! Give us a moment and '
                     'try again — we will reply shortly.',
        'date_reply': 'You can pick an available date in the calculator — button below. '
                      'Or ask for a call.',
        'hours_reply': 'Call us: +48 781 628 269.',
    },
    'ru': {
        'other': '💬 Другая услуга / вопрос',
        'frequency_question': '🔁 Как часто нужна уборка?',
        'freq_one_time': 'Разовая',
        'freq_weekly': 'Еженедельно',
        'freq_bi_weekly': 'Раз в 2 недели',
        'freq_monthly': 'Ежемесячно',
        'freq_skip': 'Пропустить',
        'contact_question': '📞 Как с вами связаться?',
        'call_me': 'Просим перезвонить',
        'calculator': 'Калькулятор цены',
        'write_text': 'Напишу здесь',
        'await_text': '💬 Отлично — напишите ваше сообщение здесь.',
        'final': '✅ Спасибо! Мы свяжемся с вами в ближайшее время. Можете сразу '
                 'рассчитать цену в калькуляторе.',
        'invalid_token': 'Не удалось найти вашу заявку. Откройте ссылку с нашего '
                         'сайта goldclean2026.pl.',
        'already_linked': 'Эта ссылка уже привязана к другому чату Telegram. '
                          'Позвоните: +48 781 628 269.',
        'price_reply': 'Точную цену рассчитает наш калькулятор — кнопка ниже.',
        'price_from': 'Цены начинаются от {price} zł.\n',
        'price_service': 'Услуга «{service}»: цены начинаются от {price} zł. '
                         'Точную сумму посчитает калькулятор — кнопка ниже.',
        'greet_reply': 'Добрый день! Чем можем помочь? Выберите услугу ниже 👇',
        'ask_price': '💰 Цены',
        'ask_date': '📅 Срок',
        'ask_service': '🧹 Услуга',
        'back': '◀ Назад',
        'menu': '🏠 Меню',
        'welcome': 'Добрый день, {name}! Это Gold Clean — профессиональная уборка '
                   'в Варшаве. Выберите услугу ниже, и мы подготовим точную цену.',
        'ask_phone': '📞 Оставьте, пожалуйста, ваш номер телефона — мы перезвоним. '
                     'Просто напишите его сообщением.',
        'slow_down': '✍️ Вы пишете очень быстро! Подождите немного и '
                     'напишите ещё раз — мы сразу ответим.',
        'date_reply': 'Свободные сроки выберете в калькуляторе — кнопка ниже. '
                      'Или попросите перезвонить.',
        'hours_reply': 'Позвоните нам: +48 781 628 269.',
    },
    'uk': {
        'other': '💬 Інша послуга / питання',
        'frequency_question': '🔁 Як часто потрібне прибирання?',
        'freq_one_time': 'Одноразово',
        'freq_weekly': 'Щотижня',
        'freq_bi_weekly': 'Раз на 2 тижні',
        'freq_monthly': 'Раз на місяць',
        'freq_skip': 'Пропустити',
        'contact_question': '📞 Як з вами зв’язатися?',
        'call_me': 'Просимо передзвонити',
        'calculator': 'Калькулятор ціни',
        'write_text': 'Напишу тут',
        'await_text': '💬 Чудово — напишіть своє повідомлення тут.',
        'final': '✅ Дякуємо! Ми зв’яжемося з вами найближчим часом. Можете одразу '
                 'розрахувати ціну в калькуляторі.',
        'invalid_token': 'Не вдалося знайти вашу заявку. Відкрийте посилання з нашого '
                         'сайту goldclean2026.pl.',
        'already_linked': 'Це посилання вже прив’язане до іншого чату Telegram. '
                          'Зателефонуйте: +48 781 628 269.',
        'price_reply': 'Точну ціну розрахує наш калькулятор — кнопка нижче.',
        'price_from': 'Ціни починаються від {price} zł.\n',
        'price_service': 'Послуга «{service}»: ціни починаються від {price} zł. '
                         'Точну суму порахує калькулятор — кнопка нижче.',
        'greet_reply': 'Добрий день! Чим можемо допомогти? Оберіть послугу нижче 👇',
        'ask_price': '💰 Ціни',
        'ask_date': '📅 Термін',
        'ask_service': '🧹 Послуга',
        'back': '◀ Назад',
        'menu': '🏠 Меню',
        'welcome': 'Добрий день, {name}! Це Gold Clean — професійне прибирання '
                   'у Варшаві. Оберіть послугу нижче, і ми підготуємо точну ціну.',
        'ask_phone': '📞 Залиште, будь ласка, свій номер телефону — ми передзвонимо. '
                     'Просто напишіть його повідомленням.',
        'slow_down': '✍️ Ви пишете дуже швидко! Зачекайте трохи і '
                     'напишіть ще раз — ми одразу відповімо.',
        'date_reply': 'Вільні терміни оберете в калькуляторі — кнопка нижче. '
                      'Або попросіть передзвонити.',
        'hours_reply': 'Зателефонуйте нам: +48 781 628 269.',
    },
}


def _bot_api(method: str, payload: dict) -> dict | None:
    """Вызов Bot API. Ошибки логируются, наружу не падают: сбой бота
    не должен ломать webhook (Telegram повторяет не-200 до бесконечности).
    Возвращает разобранный JSON (в т.ч. {'ok': False, ...}) или None."""
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    if not token:
        logger.warning('Telegram not configured')
        return None
    try:
        response = requests.post(
            f'https://api.telegram.org/bot{token}/{method}',
            json=payload, timeout=TG_TIMEOUT_SECONDS,
        )
    except Exception as e:
        logger.error('Telegram bot api %s failed: %s', method, e)
        return None
    if not response.ok:
        # 403 = лид заблокировал бота: вызывающий код помечает чат 'blocked'
        logger.error('Telegram bot api %s error: %s %s',
                     method, response.status_code, response.text[:300])
    try:
        return response.json()
    except ValueError:
        return None


def send_message(chat_id: int, text: str, reply_markup: dict | None = None) -> dict | None:
    """Сообщение в один чат. parse_mode=HTML: пользовательский текст обязан
    проходить через core.telegram._esc()."""
    payload: dict = {
        'chat_id': chat_id,
        'text': text[:MAX_MESSAGE_LEN],
        'parse_mode': 'HTML',
    }
    if reply_markup:
        payload['reply_markup'] = reply_markup
    return _bot_api('sendMessage', payload)


def edit_message_text(chat_id: int, message_id: int, text: str,
                      reply_markup: dict | None = None) -> dict | None:
    """Правка сообщения шага воронки. Если сообщение удалено/устарело —
    шлём новое, чтобы лид не застрял без кнопок."""
    payload: dict = {
        'chat_id': chat_id,
        'message_id': message_id,
        'text': text[:MAX_MESSAGE_LEN],
        'parse_mode': 'HTML',
    }
    if reply_markup:
        payload['reply_markup'] = reply_markup
    result = _bot_api('editMessageText', payload)
    if (
        result is not None
        and not result.get('ok')
        and 'message is not modified' not in str(result.get('description', ''))
    ):
        return send_message(chat_id, text, reply_markup)
    return result


def answer_callback(callback_query_id: str) -> None:
    """Снимает «часики» на кнопке у лида; результат нам не важен."""
    _bot_api('answerCallbackQuery', {'callback_query_id': callback_query_id})


def _is_blocked(result: dict | None) -> bool:
    """403 от Bot API = лид заблокировал бота."""
    return bool(result and not result.get('ok') and result.get('error_code') == 403)


def _copy(lead: Lead) -> dict:
    """UX-копия на языке лида; неизвестный язык откатывается к польскому."""
    return COPY.get(lead.language, COPY['pl'])


def calculator_url(lead: Lead) -> str:
    """Полный заказ (комнаты, м², цена, Stripe) живёт в калькуляторе сайта —
    дублировать расчёт цены в чате не нужно. ?lead= несёт токен атрибуции:
    главная запомнит лида в сессии, и созданный заказ отметит его карточку."""
    language = lead.language if lead.language in COPY else 'pl'
    return f'https://goldclean2026.pl/{language}/?lead={lead.tg_token}#calculator-section'


def get_lead_by_token(token: str) -> Lead | None:
    """Лид по токену из start-параметра; мусорные значения отсекаем до запроса."""
    if not token or len(token) > 32:
        return None
    try:
        return Lead.objects.get(tg_token=token)
    except Lead.DoesNotExist:
        return None


def _throttled(chat_id: int, lead: Lead | None = None) -> bool:
    """Лимит на один чат: secret-token уже отсекает чужих, это защита
    от зацикленного клиента и лишней нагрузки. Молчать нельзя — клиент
    видит пустоту и думает, что бот умер: поэтому одно предупреждение
    в минуту + запись в лог."""
    cache = caches['ratelimit']
    key = f'tg-bot-throttle:{chat_id}'
    try:
        current = cache.incr(key)
    except ValueError:
        cache.add(key, 1, 60)
        current = 1
    if current <= THROTTLE_LIMIT_PER_MINUTE:
        return False
    logger.warning('Чат %s: троттлинг %s действий/мин — сообщения сбрасываются',
                   chat_id, current)
    notified = cache.get(f'tg-throttle-notified:{chat_id}')
    if not notified:
        cache.add(f'tg-throttle-notified:{chat_id}', 1, 60)
        language = lead.language if lead and lead.language in COPY else 'pl'
        send_message(chat_id, COPY[language]['slow_down'])
    return True


def calculator_keyboard(lead: Lead) -> dict:
    """Клавиатура из одной кнопки-ссылки на калькулятор."""
    return {'inline_keyboard': [[
        {'text': _copy(lead)['calculator'], 'url': calculator_url(lead)},
    ]]}


def service_keyboard(lead: Lead) -> dict:
    """Кнопки активных услуг в языке лида; имена берёт modeltranslation."""
    buttons = []
    with translation.override(lead.language):
        for service in Service.objects.filter(is_active=True).order_by('order'):
            buttons.append([{
                'text': _esc(str(service))[:MAX_BUTTON_TEXT],
                'callback_data': f'svc:{service.pk}',
            }])
    buttons.append([{'text': _copy(lead)['other'], 'callback_data': 'other'}])
    return {'inline_keyboard': buttons}


def frequency_keyboard(lead: Lead) -> dict:
    copy = _copy(lead)
    rows = [
        [{'text': copy[f'freq_{key}'], 'callback_data': f'freq:{key}'}]
        for key in FREQUENCY_KEYS
    ]
    rows.append([{'text': copy['freq_skip'], 'callback_data': 'freq:skip'}])
    # навигация: назад к услугам и в самое начало
    rows.append([{'text': copy['back'], 'callback_data': 'back'},
                 {'text': copy['menu'], 'callback_data': 'menu'}])
    return {'inline_keyboard': rows}


def contact_keyboard(lead: Lead) -> dict:
    copy = _copy(lead)
    return {'inline_keyboard': [
        [{'text': copy['call_me'], 'callback_data': 'call:yes'}],
        [{'text': copy['calculator'], 'url': calculator_url(lead)}],
        [{'text': copy['write_text'], 'callback_data': 'contact:text'}],
        [{'text': copy['back'], 'callback_data': 'back'},
         {'text': copy['menu'], 'callback_data': 'menu'}],
    ]}


def final_keyboard(lead: Lead) -> dict:
    """Финал: калькулятор + возможность пройти воронку заново."""
    copy = _copy(lead)
    return {'inline_keyboard': [
        [{'text': copy['calculator'], 'url': calculator_url(lead)}],
        [{'text': copy['menu'], 'callback_data': 'menu'}],
    ]}


def fallback_keyboard(lead: Lead) -> dict:
    """Кнопки-подсказки после нераспознанного сообщения: лид сам
    выбирает тему, не дожидаясь менеджера."""
    copy = _copy(lead)
    return {'inline_keyboard': [
        [{'text': copy['ask_price'], 'callback_data': 'ask:price'},
         {'text': copy['ask_date'], 'callback_data': 'ask:date'}],
        [{'text': copy['ask_service'], 'callback_data': 'ask:service'},
         {'text': copy['calculator'], 'url': calculator_url(lead)}],
    ]}


def _send_or_mark(lead: Lead, text: str, reply_markup: dict | None = None) -> None:
    """Отправка в чат лида: после блокировки бота не долбим API зря."""
    if lead.tg_state == 'blocked' or not lead.tg_chat_id:
        return
    result = send_message(lead.tg_chat_id, text, reply_markup)
    if _is_blocked(result) and lead.tg_state != 'blocked':
        lead.tg_state = 'blocked'
        lead.save(update_fields=['tg_state'])
        logger.warning('Лид %s заблокировал бота', lead.pk)


def handle_start(lead: Lead, chat_id: int) -> None:
    """Deep-link Start: биндим чат лида и здороваемся с кнопками услуг."""
    if _throttled(chat_id, lead):
        return
    if lead.tg_chat_id and lead.tg_chat_id != chat_id:
        # Токен привязан к другому чату: не пересвязываем и не показываем
        # имя лида — ссылку могли переслать постороннему
        send_message(chat_id, _copy(lead)['already_linked'])
        return
    lead.tg_chat_id = chat_id
    if not lead.tg_opted_in_at:
        lead.tg_opted_in_at = timezone.now()
    lead.save(update_fields=['tg_chat_id', 'tg_opted_in_at'])
    _send_or_mark(lead, _greeting_text(lead), reply_markup=service_keyboard(lead))


def _greeting_text(lead: Lead) -> str:
    """Приветствие по языку лида; нужно и при возврате в начало воронки.
    Клиентам без заявки (source='bot') — текст без «мы получили заявку»."""
    if lead.source == 'bot':
        return _copy(lead)['welcome'].replace('{name}', _esc(lead.name or ''))
    config = SiteConfiguration.get_solo()
    greeting = getattr(config, f'tg_greeting_{lead.language}', '') or config.tg_greeting_pl
    return greeting.replace('{name}', _esc(lead.name or ''))


def _create_bot_lead(update: dict) -> Lead | None:
    """Open door: человек открыл бота без заявки (поиск, ссылка из био,
    пересланное имя) — заводим лёгкую карточку; имя и язык берём из его
    Telegram-профиля. Телефон спросим в чате, когда попросит перезвонить."""
    from_info = (update.get('message') or {}).get('from') or {}
    name = ' '.join(
        filter(None, [from_info.get('first_name'), from_info.get('last_name')])
    ).strip()
    if not name:
        return None
    language = (from_info.get('language_code') or 'pl').split('-')[0]
    if language not in COPY:
        language = 'pl'
    return Lead.objects.create(
        name=name, phone='', email='', source='bot', status='new',
        language=language,
    )


def handle_callback(lead: Lead, data: str, message_id: int) -> None:
    """Шаги воронки: услуга → частота → предпочтение связи → итог."""
    if not data or not lead.tg_chat_id or _throttled(lead.tg_chat_id, lead):
        return
    copy = _copy(lead)
    choices = dict(lead.tg_choices or {})

    if data.startswith('svc:'):
        try:
            service = Service.objects.get(pk=int(data.split(':', 1)[1]), is_active=True)
        except (ValueError, TypeError, Service.DoesNotExist):
            return
        with translation.override(lead.language):
            choices['service'] = _esc(str(service))
        choices['service_id'] = service.pk
        lead.tg_choices = choices
        lead.tg_state = 'frequency'
        lead.save(update_fields=['tg_choices', 'tg_state'])
        edit_message_text(lead.tg_chat_id, message_id, copy['frequency_question'],
                          reply_markup=frequency_keyboard(lead))

    elif data.startswith('freq:'):
        value = data.split(':', 1)[1]
        if value != 'skip' and value not in FREQUENCY_KEYS:
            return
        choices['frequency'] = '' if value == 'skip' else value
        lead.tg_choices = choices
        lead.tg_state = 'contact'
        lead.save(update_fields=['tg_choices', 'tg_state'])
        edit_message_text(lead.tg_chat_id, message_id, copy['contact_question'],
                          reply_markup=contact_keyboard(lead))

    elif data in ('call:yes', 'other'):
        if data == 'call:yes' and not lead.phone:
            # Клиент без номера (open door): итог невозможен без телефона —
            # спрашиваем в чате; карточка придёт менеджерам после ввода
            lead.tg_state = 'await_phone'
            lead.save(update_fields=['tg_state'])
            _send_or_mark(lead, copy['ask_phone'])
            note = (
                '📞 <b>Лид #' + str(lead.pk) + ' просит перезвонить</b>\n\n'
                '👤 ' + _esc(lead.name or '-') + ' — номера пока нет.\n'
                '🤖 Бот спрашивает телефон в чате; карточка придёт после ввода.'
            )
            send_telegram(note)
            return
        # Итог: уведомляем рабочий чат один раз за жизнь лида. Guard по
        # истории выбора, а не по состоянию — иначе возврат меню сделал бы
        # повторное прохождение воронки вторым уведомлением.
        already_done = bool(choices.get('contact'))
        choices['contact'] = 'call' if data == 'call:yes' else 'other'
        lead.tg_choices = choices
        lead.tg_state = 'done'
        lead.save(update_fields=['tg_choices', 'tg_state'])
        _send_or_mark(lead, copy['final'], reply_markup=final_keyboard(lead))
        if not already_done:
            notify_company_funnel(lead)

    elif data == 'back':
        # шаг назад: с шага контакта — к частоте, раньше — к услугам.
        # Прошлые выборы не стираем: новый выбор просто перезапишет их.
        if lead.tg_state == 'contact':
            lead.tg_state = 'frequency'
            lead.save(update_fields=['tg_state'])
            edit_message_text(lead.tg_chat_id, message_id, copy['frequency_question'],
                              reply_markup=frequency_keyboard(lead))
        else:
            lead.tg_state = ''
            lead.save(update_fields=['tg_state'])
            edit_message_text(lead.tg_chat_id, message_id, _greeting_text(lead),
                              reply_markup=service_keyboard(lead))

    elif data == 'menu':
        # в начало: выбор услуги; работает и с финального сообщения
        lead.tg_state = ''
        lead.save(update_fields=['tg_state'])
        edit_message_text(lead.tg_chat_id, message_id, _greeting_text(lead),
                          reply_markup=service_keyboard(lead))

    elif data == 'contact:text':
        _send_or_mark(lead, copy['await_text'])

    elif data == 'ask:price':
        # быстрый выбор темы с кнопки-подсказки: минимум цены из БД
        base_min = _min_service_price()
        note = (copy['price_from'].format(price=int(base_min))
                if base_min is not None else '')
        _send_or_mark(lead, note + copy['price_reply'],
                      reply_markup=calculator_keyboard(lead))

    elif data == 'ask:date':
        _send_or_mark(lead, copy['date_reply'], reply_markup=calculator_keyboard(lead))

    elif data == 'ask:service':
        # возврат в воронку кнопками услуг
        _send_or_mark(lead, copy['greet_reply'], reply_markup=service_keyboard(lead))


def _reply_to_lead(lead: Lead, text: str, reply_markup: dict | None = None) -> None:
    """Ответ лиду + зеркало в рабочий чат: Анна читает диалог как ленту —
    сообщение лида пересылается рядом (forward_lead_text)."""
    _send_or_mark(lead, text, reply_markup)
    mirror_bot_reply(lead, text)


def mirror_bot_reply(lead: Lead, reply_text: str) -> None:
    """Зеркало ответа бота в рабочий чат, чтобы менеджер видел диалог целиком."""
    crm = 'https://goldclean2026.pl' + admin_path(f'core/lead/{lead.pk}/change/')
    msg = (
        '🤖 <b>Бот ответил лиду #' + str(lead.pk) + '</b>\n\n'
        + _esc(reply_text) + '\n\n'
        + '👉 <a href="' + crm + '">Открыть в CRM</a>'
    )
    send_telegram(msg)


def handle_text(lead: Lead, text: str) -> None:
    """Свободный текст: мгновенный автоответ (ключевые намерения или дефолт)
    и пересылка менеджерам — лид не остаётся без ответа."""
    if not lead.tg_chat_id or _throttled(lead.tg_chat_id, lead):
        return
    copy = _copy(lead)
    lowered = (text or '').lower()
    # сначала вопрос: рабочий чат читается сверху вниз — вопрос, затем ответ
    forward_lead_text(lead, text)
    if lead.tg_state == 'await_phone':
        # бот ждёт номер (open-door клиент без телефона): похожее на номер
        # сообщение сохраняем и завершаем воронку
        normalized = re.sub(r'[\s\-()\.,]', '', (text or ''))
        if re.fullmatch(r'\+?\d{7,15}', normalized):
            choices = dict(lead.tg_choices or {})
            if not choices.get('contact'):
                choices['contact'] = 'call'
            lead.phone = normalized[:20]
            lead.tg_choices = choices
            lead.tg_state = 'done'
            lead.save(update_fields=['phone', 'tg_choices', 'tg_state'])
            _reply_to_lead(lead, copy['final'], reply_markup=final_keyboard(lead))
            notify_company_funnel(lead)
            return
        # не похоже на телефон — дальше обычная лестница ответов; состояние
        # await_phone сохраняется, номер можно прислать следующим сообщением
    # 1. Ответы Анны (BotFaq): её формулировки главнее встроенных намерений
    faq_answer = _match_faq(lead, lowered)
    if faq_answer:
        _reply_to_lead(lead, faq_answer, reply_markup=calculator_keyboard(lead))
    else:
        intent = next(
            (name for name, words in KEYWORD_INTENTS.items() if any(w in lowered for w in words)),
            None,
        )
        if intent == 'price':
            # Названную услугу узнаём по её имени; базовая цена — факт из БД,
            # выдумывать суммы нельзя
            service_line = _service_price_line(lead, lowered)
            if service_line:
                _reply_to_lead(lead, service_line, reply_markup=calculator_keyboard(lead))
            else:
                base_min = _min_service_price()
                note = (copy['price_from'].format(price=int(base_min))
                        if base_min is not None else '')
                _reply_to_lead(lead, note + copy['price_reply'],
                               reply_markup=calculator_keyboard(lead))
        elif intent == 'date':
            _reply_to_lead(lead, copy['date_reply'], reply_markup=calculator_keyboard(lead))
        elif intent == 'hours':
            _reply_to_lead(lead, copy['hours_reply'], reply_markup=calculator_keyboard(lead))
        elif intent == 'greet':
            # приветствие возвращает лида в воронку кнопками услуг
            _reply_to_lead(lead, copy['greet_reply'], reply_markup=service_keyboard(lead))
        else:
            # Длинный хвост: ИИ отвечает только по фактам сайта; любой
            # сбой/выключенность → умный дефолт с кнопками-подсказками
            ai_answer = ai_reply(lead, text)
            if ai_answer:
                _reply_to_lead(lead, ai_answer, reply_markup=calculator_keyboard(lead))
            else:
                config = SiteConfiguration.get_solo()
                autoreply = getattr(config, f'tg_autoreply_{lead.language}', '') or config.tg_autoreply_pl
                _reply_to_lead(lead, autoreply, reply_markup=fallback_keyboard(lead))


def _match_faq(lead: Lead, lowered: str) -> str:
    """Ответ Анны по триггерам BotFaq; приоритет над встроенными намерениями.
    Пустая строка = совпадения нет."""
    for faq in BotFaq.objects.filter(is_active=True).order_by('order', 'pk'):
        for raw in faq.patterns.split(','):
            pattern = raw.strip().lower()
            if pattern and pattern in lowered:
                answer = getattr(faq, f'answer_{lead.language}', '') or faq.answer_pl
                if answer:
                    return answer
    return ''


def _min_service_price():
    """Минимальная цена «от» по активным услугам. У вариант-услуг (химчистка)
    base_price нулевой — считаем их минимальный активный вариант."""
    prices = [
        s.from_price
        for s in Service.objects.filter(is_active=True).prefetch_related('variants')
    ]
    return min(prices) if prices else None


def _service_price_line(lead: Lead, lowered: str) -> str:
    """Ищет в тексте название активной услуги (на языке лида) и отвечает её
    базовой ценой. Пустая строка = услуга не названа."""
    copy = _copy(lead)
    with translation.override(lead.language):
        for service in Service.objects.filter(is_active=True).order_by('order').prefetch_related('variants'):
            name = str(service).strip().lower()
            if name and name in lowered:
                return copy['price_service'].format(
                    service=_esc(str(service)), price=int(service.from_price))
    return ''


def forward_lead_text(lead: Lead, text: str) -> None:
    """Копия каждого сообщения лида в рабочий чат — менеджер видит всё."""
    crm = 'https://goldclean2026.pl' + admin_path(f'core/lead/{lead.pk}/change/')
    msg = (
        '💬 <b>Лид #' + str(lead.pk) + ' пишет в боте</b>\n\n'
        + _esc(lead.name or '-') + ' (' + _esc(lead.phone or '-') + ')\n\n'
        + _esc(text) + '\n\n'
        + '👉 <a href="' + crm + '">Открыть в CRM</a>'
    )
    send_telegram(msg)


def notify_company_funnel(lead: Lead) -> None:
    """Итог воронки в рабочий чат: что выбрал лид и как связаться."""
    choices = lead.tg_choices or {}
    crm = 'https://goldclean2026.pl' + admin_path(f'core/lead/{lead.pk}/change/')
    frequency = FREQUENCY_LABELS_RU.get(choices.get('frequency') or '', '')
    msg = (
        '🤖 <b>Лид прошёл воронку в боте</b>\n\n'
        '👤 ' + _esc(lead.name or '-') + '\n'
        '📞 ' + _esc(lead.phone or '-') + '\n'
        '🧹 Услуга: ' + _esc(choices.get('service') or '-') + '\n'
        '🔁 Частота: ' + _esc(frequency or '-') + '\n'
        '📞 Просит связаться\n\n'
        '👉 <a href="' + crm + '">Открыть в CRM</a>'
    )
    send_telegram(msg)


def _lead_by_chat(chat_id: int | None) -> Lead | None:
    """Лид по привязанному чату; при повторных заявках одного человека
    берём самую свежую."""
    if not chat_id:
        return None
    return Lead.objects.filter(tg_chat_id=chat_id).order_by('-created_at').first()


def handle_update(update: dict) -> None:
    """Один update из webhook: /start, текст лида или нажатая кнопка.
    Может вызываться только из telegram_webhook — он уже сверил secret."""
    message = update.get('message') or {}
    chat_id = (message.get('chat') or {}).get('id')
    if chat_id and message.get('text'):
        text = message['text'].strip()
        if text.startswith('/start'):
            # start бывает и без payload: бот открыли напрямую, не по ссылке
            parts = text.split(maxsplit=1)
            lead = get_lead_by_token(parts[1].strip() if len(parts) > 1 else '')
            if lead is None:
                # open door: уже известный чат → перезапуск воронки того же
                # клиента; совсем новый человек → заводим лёгкую карточку
                existing = _lead_by_chat(chat_id)
                if existing is not None:
                    lead = existing
                else:
                    lead = _create_bot_lead(update)
            if lead:
                handle_start(lead, chat_id)
            elif not _throttled(chat_id):
                send_message(chat_id, COPY['pl']['invalid_token'])
        else:
            lead = _lead_by_chat(chat_id)
            if lead:
                handle_text(lead, text)
            elif not _throttled(chat_id):
                # неизвестный чат: вежливый отказ без персональных данных
                send_message(chat_id, COPY['pl']['invalid_token'])
        return

    callback = update.get('callback_query') or {}
    if callback:
        # Сначала снимаем «часики» с кнопки, потом обрабатываем: лид
        # не должен ждать DB-записи и вызова editMessageText
        answer_callback(callback.get('id', ''))
        callback_chat = ((callback.get('message') or {}).get('chat') or {}).get('id')
        lead = _lead_by_chat(callback_chat)
        if lead:
            handle_callback(
                lead,
                callback.get('data', ''),
                (callback.get('message') or {}).get('message_id') or 0,
            )
