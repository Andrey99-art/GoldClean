# ПУТЬ: core/management/commands/setup_telegram_webhook.py
# КОНТЕКСТ: разовая привязка webhook бота лидов на продакшене (запускает владелец).
# При DEBUG=True команда отказывается работать без --force, чтобы локально
# случайно не переключить живой webhook.

import json
import logging

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger(__name__)

WEBHOOK_URL = 'https://goldclean2026.pl/telegram/webhook/'
TG_TIMEOUT_SECONDS = 10


class Command(BaseCommand):
    help = 'Привязывает (или удаляет) Telegram webhook для бота лидов.'

    def add_arguments(self, parser) -> None:
        parser.add_argument('--delete', action='store_true',
                            help='Удалить webhook вместо установки')
        parser.add_argument('--force', action='store_true',
                            help='Разрешить запуск при DEBUG=True')

    def handle(self, *args, **options) -> None:
        token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
        secret = getattr(settings, 'TELEGRAM_WEBHOOK_SECRET', '')
        if settings.DEBUG and not options['force']:
            raise CommandError('DEBUG=True: живой вызов Telegram запрещён; добавьте --force.')
        if not token:
            raise CommandError('TELEGRAM_BOT_TOKEN не задан в .env.')

        if options['delete']:
            self._call('deleteWebhook', {'drop_pending_updates': True})
            self.stdout.write(self.style.SUCCESS('Webhook удалён.'))
        else:
            if not secret:
                raise CommandError('TELEGRAM_WEBHOOK_SECRET не задан в .env.')
            self._call('setWebhook', {
                'url': WEBHOOK_URL,
                'secret_token': secret,
                'allowed_updates': json.dumps(['message', 'callback_query']),
                'drop_pending_updates': True,
            })
            self.stdout.write(self.style.SUCCESS(f'Webhook установлен: {WEBHOOK_URL}'))

        info = self._call('getWebhookInfo', {})
        result = info.get('result', {})
        self.stdout.write(f"URL: {result.get('url', '')}")
        self.stdout.write(f"pending_update_count: {result.get('pending_update_count', 0)}")
        if result.get('last_error_message'):
            self.stdout.write(self.style.WARNING(
                f"last_error: {result.get('last_error_message')}"))

    def _call(self, method: str, payload: dict) -> dict:
        """Живой вызов Bot API; ошибка команды — не падение сервера."""
        try:
            response = requests.post(
                f'https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}',
                json=payload, timeout=TG_TIMEOUT_SECONDS,
            )
            data = response.json()
        except (requests.RequestException, ValueError) as e:
            raise CommandError(f'Bot API {method} недоступен: {e}') from e
        if not data.get('ok'):
            raise CommandError(f'Bot API {method}: {data.get("description", "ошибка")}')
        return data
