# ПУТЬ: core/ai_reply.py
# КОНТЕКСТ: длинный хвост сообщений лида (всё, что не поймали FAQ и
# встроенные намерения). ИИ отвечает ТОЛЬКО по фактам сайта — услуги,
# цены из БД, ответы Анны, политики; непокрытое — вежливый перенос на
# менеджера. Любой сбой/лимит/выключенность → пустая строка, и бот
# отвечает умным дефолтом с кнопками — бизнес ничего не теряет.

import logging

import requests
from django.conf import settings
from django.core.cache import caches
from django.utils import translation

from core.models import BotFaq, Lead, SiteConfiguration
from products.models import Service

logger = logging.getLogger(__name__)

AI_TIMEOUT_SECONDS = 8
MAX_INCOMING_CHARS = 1500  # длиннее — не гоняем через API, отвечаем дефолтом
MAX_REPLY_CHARS = 600
AI_DAILY_CAP = 100  # страховка от сюрпризов бесплатной квоты

SYSTEM_PROMPT = (
    'You are the customer-reply assistant of Gold Clean, a professional '
    'cleaning company in Warsaw. Reply in the SAME language as the '
    "customer's message (Polish, English, Russian or Ukrainian). "
    'Rules: answer ONLY from the FACTS block. If the FACTS do not fully '
    'answer the question, do not guess: say briefly that the manager will '
    'confirm details by phone and invite the customer to use the price '
    'calculator (a button is attached under your message). NEVER invent '
    'or modify prices, discounts, dates, availability or policies. '
    'No markdown, no hashtags, at most one emoji, 1-3 short sentences, '
    'warm and professional.'
)


def _facts_sheet(lead: Lead) -> str:
    """Компактный блок фактов из БД — только то, что можно говорить
    клиенту. Имена и телефоны лида сюда не попадают (минимум данных
    уходит во внешний API)."""
    config = SiteConfiguration.get_solo()
    lines = []
    with translation.override(lead.language):
        for service in Service.objects.filter(is_active=True).order_by('order'):
            lines.append(f'- Service "{str(service)}": from {int(service.base_price)} zl')
    lines.append('- Payment: cash after cleaning or card online when ordering.')
    lines.append(f'- Cancellation fee when cancelling less than 24h before: '
                 f'{int(config.cancellation_fee)} zl.')
    if config.subscription_discount_enabled:
        lines.append(f'- Regular cleaning discounts: weekly -{config.discount_weekly}%, '
                     f'every 2 weeks -{config.discount_bi_weekly}%, '
                     f'monthly -{config.discount_monthly}%.')
    if config.new_client_discount_enabled:
        lines.append(f'- New client discount on the first order: '
                     f'{config.new_client_discount_percent}%.')
    for faq in BotFaq.objects.filter(is_active=True).order_by('order', 'pk'):
        answer = getattr(faq, f'answer_{lead.language}', '') or faq.answer_pl
        if answer:
            lines.append(f'- Topic "{faq.name}" (triggers: {faq.patterns}): {answer}')
    lines.append('- Phone: +48 781 628 269. Website with price calculator: goldclean2026.pl.')
    return '\n'.join(lines)


def ai_reply(lead: Lead, text: str) -> str:
    """Ответ ИИ только по фактам; '' = не отвечаем ИИ (выключено/сбой/лимит),
    вызывающий код шлёт умный дефолт с кнопками."""
    if not getattr(settings, 'TG_AI_REPLY_ENABLED', False):
        return ''
    if not getattr(settings, 'TG_AI_API_KEY', ''):
        return ''
    message = (text or '').strip()
    if not message or len(message) > MAX_INCOMING_CHARS:
        return ''
    cache = caches['ratelimit']
    try:
        today_calls = cache.incr('tg-ai-daily')
    except ValueError:
        cache.add('tg-ai-daily', 1, 86400)
        today_calls = 1
    if today_calls > AI_DAILY_CAP:
        logger.info('AI daily cap reached — лид получает дефолт с кнопками')
        return ''
    try:
        payload = {
            'system_instruction': {
                'parts': [{'text': SYSTEM_PROMPT + '\n\nFACTS:\n' + _facts_sheet(lead)}],
            },
            'contents': [{'parts': [{'text': message}]}],
            'generationConfig': {'temperature': 0, 'maxOutputTokens': 200},
        }
        model = getattr(settings, 'TG_AI_MODEL', 'gemini-2.5-flash')
        url = (f'https://generativelanguage.googleapis.com/v1beta/models/'
               f'{model}:generateContent?key={settings.TG_AI_API_KEY}')
        response = requests.post(url, json=payload, timeout=AI_TIMEOUT_SECONDS)
        data = response.json()
        if not response.ok:
            # квота/имя модели/лимит — рабочая ситуация, лид получит дефолт
            logger.warning('AI reply api error: %s %s',
                           response.status_code, str(data.get('error', ''))[:200])
            return ''
        candidates = data.get('candidates') or []
        parts = ((candidates[0] or {}).get('content') or {}).get('parts') or []
        answer = ' '.join(p.get('text', '') for p in parts).strip()
    except Exception as e:
        logger.warning('AI reply failed: %s', e)
        return ''
    # если модель добавила разметку вопреки правилам — снимаем
    for marker in ('**', '__', '###', '##', '#'):
        answer = answer.replace(marker, '')
    return answer[:MAX_REPLY_CHARS]
