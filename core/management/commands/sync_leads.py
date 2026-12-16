"""
Management command для синхронизации лидов из Google Sheets в Django.
Google Sheets: "GoldClean Wars. Leads"
Запуск: python manage.py sync_leads
"""
import hashlib
import os
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.conf import settings

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from core.models import Lead
from core.outreach import maybe_send_instagram_optin_email
from core.telegram import check_telegram_token, notify_new_lead


SPREADSHEET_ID = '1R6c9IgXe19xVGO1PfOO9HmWv2UEwIdytCJstruA-1sg'
RANGE_NAME = 'Аркуш1!A1:Q'  # 1-я строка = заголовки, данные — со 2-й
SCOPES = ['https://www.googleapis.com/auth/spreadsheets.readonly']

# Живые заголовки листа (сверены 16.12.2026). Колонки ищем по ним, а не по
# фиксированным индексам: сдвиг/переименование в Sheets раньше ломало синк
# молча. «Откуда пришел» и «Месяц» никем не читаются — не требуем их.
REQUIRED_HEADERS = (
    'Имя Фамилия',
    'Время поступления',
    'Услуга',
    'Телефон',
    'Email',
    'Время обработки заявки',
    'Статус обработки',
    'Аудитория',
    'Статус заказа',
    'Комментарии (детали)',
    'На какую сумму заказали',
    'Кампания',
    'Группа объявлений',
    'Платформа',
    'Форма',
)


class Command(BaseCommand):
    help = 'Синхронизация лидов из Google Sheets (Instagram Lead Ads) в Django'

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Показать что будет синхронизировано, без записи в БД',
        )

    def _print_heartbeat(self, telegram_field: str, rows_count: int, created: int,
                         row_dupes: int, content_dupes: int, errors: int) -> None:
        """Единственная строка с часами для cron-лога: сам cron метки
        времени не ставит, без неё потеря лидов невидима (инцидент 13-16.12)."""
        self.stdout.write(
            f'⏰ {timezone.now():%Y-%m-%d %H:%M} UTC | строк: {rows_count} | '
            f'создано: {created} | дубль-строка: {row_dupes} | '
            f'дубль-контент: {content_dupes} | ошибок: {errors} | '
            f'telegram: {telegram_field}'
        )

    @staticmethod
    def _telegram_field(problem: str) -> str:
        return 'OK' if not problem else f'⚠️ {problem}'

    def handle(self, *args, **options) -> None:
        dry_run = options['dry_run']

        self.stdout.write('🔄 Начинаю синхронизацию лидов из Google Sheets...')

        created_count = 0
        row_dupe_count = 0
        content_dupe_count = 0
        error_count = 0
        telegram_problem = ''

        # Предполёт Telegram: пустые настройки или мёртвый токен не должны
        # молча глотать уведомления (инцидент 13-16.12.2026).
        token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
        chat_ids = getattr(settings, 'TELEGRAM_CHAT_IDS', [])
        if not token or not chat_ids:
            self.stdout.write('⚠️ Telegram не настроен: TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_IDS пусты')
            telegram_problem = 'не настроен'
        elif not dry_run:
            # контракт dry-run: ни одного обращения к Telegram
            token_ok, token_reason = check_telegram_token()
            if not token_ok:
                self.stdout.write(f'⚠️ Telegram-токен мёртв: {token_reason}')
                telegram_problem = f'токен: {token_reason}'

        # Подключение к Google Sheets
        creds_path = os.path.join(settings.BASE_DIR, 'credentials.json')
        if not os.path.exists(creds_path):
            self.stderr.write(self.style.ERROR(f'❌ Файл credentials.json не найден: {creds_path}'))
            self._print_heartbeat(self._telegram_field(telegram_problem), 0, 0, 0, 0, 0)
            return

        try:
            creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
            service = build('sheets', 'v4', credentials=creds)
            sheet = service.spreadsheets()

            result = sheet.values().get(
                spreadsheetId=SPREADSHEET_ID,
                range=RANGE_NAME
            ).execute()

            rows = result.get('values', [])

        except Exception as e:
            self.stderr.write(self.style.ERROR(f'❌ Ошибка подключения к Google Sheets: {e}'))
            self._print_heartbeat(self._telegram_field(telegram_problem), 0, 0, 0, 0, 0)
            return

        data_rows = rows[1:]  # строка 1 — заголовки
        self.stdout.write(f'📊 Найдено строк в таблице: {len(data_rows)}')

        # Карта «заголовок → индекс» по 1-й строке: strip+casefold гасят
        # регистр и лишние пробелы при переименовании колонок владельцем.
        header_map: dict[str, int] = {}
        for idx, header in enumerate(rows[0] if rows else []):
            normalized = str(header).strip().casefold()
            if normalized and normalized not in header_map:
                header_map[normalized] = idx

        missing = [h for h in REQUIRED_HEADERS if h.strip().casefold() not in header_map]
        if missing:
            # Проваливаемся громко: недостающие заголовки значат, что лист
            # перестроен, и молчаливый синк записал бы мусор не в те колонки.
            # CommandError пишет stderr и выходит с кодом 1.
            message = 'Отсутствуют заголовки Google Sheets: ' + ', '.join(missing)
            self.stdout.write(self.style.ERROR(f'❌ {message}'))
            self._print_heartbeat(self._telegram_field(telegram_problem), len(data_rows), 0, 0, 0, 0)
            raise CommandError(message)

        for i, row in enumerate(data_rows, start=2):  # start=2: строка 1 = заголовки
            # Пропускаем пустые строки
            if not row:
                continue

            def get_col(header: str, default: str = '') -> str:
                idx = header_map[header.strip().casefold()]
                return row[idx].strip() if idx < len(row) and row[idx] else default

            # Пустая ячейка «Имя Фамилия» (раньше row[0]) = пустая строка
            name = get_col('Имя Фамилия')
            if not name:
                continue

            # Проверяем, есть ли уже такой лид (по номеру строки)
            if Lead.objects.filter(sheets_row_id=i).exists():
                row_dupe_count += 1
                continue

            try:
                # интеграция экранирует ведущий '+' точкой ('.+48…') — снимаем
                phone = get_col('Телефон').lstrip(".'")
                email = get_col('Email')

                if not name and not phone:
                    continue

                # Парсим дату поступления
                lead_received_at = None
                date_str = get_col('Время поступления')
                if date_str:
                    for fmt in ('%d.%m.%Y %H:%M', '%Y-%m-%d %H:%M', '%d.%m.%Y'):
                        try:
                            naive_dt = datetime.strptime(date_str, fmt)
                            lead_received_at = timezone.make_aware(naive_dt)
                            break
                        except ValueError:
                            continue

                # Определяем источник
                platform_raw = get_col('Платформа').lower()
                if platform_raw == 'ig':
                    source = 'instagram'
                    platform = 'ig'
                elif platform_raw == 'fb':
                    source = 'facebook'
                    platform = 'fb'
                else:
                    source = 'other'
                    platform = platform_raw

                # Статус обработки
                processing_raw = get_col('Статус обработки').lower()
                if 'обработана' in processing_raw:
                    processing_status = 'processed'
                else:
                    processing_status = 'not_processed'

                # Статус заказа
                order_raw = get_col('Статус заказа').lower()
                if 'в процессе' in order_raw or 'in progress' in order_raw:
                    order_status = 'in_progress'
                elif 'не заказал' in order_raw:
                    order_status = 'not_ordered'
                elif order_raw:
                    order_status = 'ordered'
                else:
                    order_status = 'not_ordered'

                # Сумма заказа
                order_amount = None
                amount_str = get_col('На какую сумму заказали')
                if amount_str:
                    try:
                        order_amount = float(amount_str.replace(',', '.').replace(' ', '').replace('zł', ''))
                    except ValueError:
                        pass

                # Контентный дедуп: та же заявка, пересобранная на новой
                # строке листа, не должна попадать в CRM дважды.
                content_hash = hashlib.sha1('|'.join([
                    name,
                    phone,
                    email,
                    date_str,
                    get_col('Услуга'),
                ]).encode('utf-8')).hexdigest()

                if Lead.objects.filter(sheets_content_hash=content_hash).exists():
                    content_dupe_count += 1
                    continue

                if dry_run:
                    self.stdout.write(f'  [DRY RUN] Строка {i}: {name} | {phone} | {get_col("Услуга")} | {source}')
                    created_count += 1
                    continue

                lead = Lead.objects.create(
                    name=name,
                    phone=phone,
                    email=email,
                    message=get_col('Комментарии (детали)'),
                    service_name=get_col('Услуга'),
                    source=source,
                    platform=platform,
                    audience=get_col('Аудитория'),
                    campaign=get_col('Кампания'),
                    ad_group=get_col('Группа объявлений'),
                    processing_time=get_col('Время обработки заявки'),
                    processing_status=processing_status,
                    order_status=order_status,
                    order_amount=order_amount,
                    lead_received_at=lead_received_at,
                    admin_notes=f"Форма: {get_col('Форма')}",
                    sheets_row_id=i,
                    sheets_content_hash=content_hash,
                    status='new',
                )
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'  ✅ Строка {i}: {name} ({phone})'))
                try:
                    summary = notify_new_lead(lead)
                    # Громкие строки неудач: cron пишет stdout в лог, иначе
                    # потеря уведомлений невидима (инцидент 13-16.12.2026)
                    for chat_id, ok, status_code, description in summary:
                        if not ok:
                            if not telegram_problem:
                                telegram_problem = f'чат {chat_id}: {status_code} {description}'
                            self.stdout.write(f'  ⚠️ Telegram: чат {chat_id}: {status_code} {description}')
                except Exception as e:
                    if not telegram_problem:
                        telegram_problem = f'исключение: {e}'
                    self.stderr.write(f'  ⚠️ Telegram: {e}')
                try:
                    # письмо лиду с deep-link бота; флаг TG_LEAD_EMAIL_ENABLED
                    maybe_send_instagram_optin_email(lead)
                except Exception as e:
                    self.stderr.write(f'  ⚠️ Opt-in email: {e}')

            except Exception as e:
                error_count += 1
                self.stderr.write(self.style.ERROR(f'  ❌ Строка {i}: {e}'))

        self.stdout.write('')
        self._print_heartbeat(
            self._telegram_field(telegram_problem),
            len(data_rows),
            created_count,
            row_dupe_count,
            content_dupe_count,
            error_count,
        )
