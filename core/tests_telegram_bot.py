# ПУТЬ: core/tests_telegram_bot.py
# КОНТЕКСТ: логика бота лидов без живых вызовов Telegram: requests мокается
# на весь класс, токен тестовый, уведомления в рабочий чат замоканы.

import json
from io import StringIO
from unittest import mock

from django.core.cache import caches
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from core import telegram_bot
from core.models import BotFaq, Lead, SiteConfiguration
from products.models import Service


def make_lead(**kwargs) -> Lead:
    defaults = dict(name='Jan', phone='+48123123123', email='jan@example.com', language='pl')
    defaults.update(kwargs)
    return Lead.objects.create(**defaults)


def ok_response(payload: dict | None = None) -> mock.Mock:
    response = mock.Mock()
    response.ok = True
    response.status_code = 200
    response.text = '{"ok": true}'
    response.json.return_value = payload if payload is not None else {'ok': True, 'result': True}
    return response


def error_response(status: int, payload: dict) -> mock.Mock:
    response = mock.Mock()
    response.ok = False
    response.status_code = status
    response.text = json.dumps(payload)
    response.json.return_value = payload
    return response


BOT_TEST_SETTINGS = dict(
    # фейковый токен: даже вырвавшийся из мока вызов упадёт авторизацией
    TELEGRAM_BOT_TOKEN='test-token',
    CACHES={
        'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
        'ratelimit': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
    },
)


@override_settings(**BOT_TEST_SETTINGS)
class BotTestCase(TestCase):
    """Заготовка: чистый ratelimit-кэш, замоканный requests.post и send_telegram."""

    def setUp(self) -> None:
        caches['ratelimit'].clear()
        # Тесты минимальной цены строят свой каталог из фикстур: вариант-услуга
        # из контент-миграции (химчистка, 16 zł/m²) не должна менять их ожидания.
        Service.objects.filter(is_variant_based=True).update(is_active=False)
        patcher = mock.patch.object(telegram_bot.requests, 'post')
        self.bot_post = patcher.start()
        self.bot_post.return_value = ok_response()
        self.addCleanup(patcher.stop)
        notify_patcher = mock.patch('core.telegram_bot.send_telegram')
        self.company_notify = notify_patcher.start()
        self.addCleanup(notify_patcher.stop)

    def bot_calls(self) -> list:
        """Только вызовы бота (json=); рассылка компании идёт с data=."""
        return [c for c in self.bot_post.call_args_list if 'json' in c.kwargs]


class TransportTest(BotTestCase):
    def test_missing_token_returns_none(self) -> None:
        with override_settings(TELEGRAM_BOT_TOKEN=''):
            self.assertIsNone(telegram_bot._bot_api('sendMessage', {'chat_id': 1}))
        self.bot_post.assert_not_called()

    def test_network_failure_does_not_raise(self) -> None:
        # webhook обязан ответить Telegram 200 даже при сетевом сбое
        self.bot_post.side_effect = telegram_bot.requests.exceptions.Timeout('boom')
        self.assertIsNone(telegram_bot._bot_api('sendMessage', {'chat_id': 1}))


class TokenLookupTest(BotTestCase):
    def test_token_roundtrip(self) -> None:
        lead = make_lead()
        self.assertEqual(telegram_bot.get_lead_by_token(lead.tg_token), lead)

    def test_garbage_tokens_return_none(self) -> None:
        for token in ('', 'x' * 33, 'no-such-token'):
            self.assertIsNone(telegram_bot.get_lead_by_token(token))


class StartHandlingTest(BotTestCase):
    def test_start_binds_chat_and_greets_with_name(self) -> None:
        lead = make_lead(name='Anna')
        config = SiteConfiguration.get_solo()
        config.tg_greeting_pl = 'Cześć {name}!'
        config.save()
        telegram_bot.handle_start(lead, chat_id=555)
        lead.refresh_from_db()
        self.assertEqual(lead.tg_chat_id, 555)
        self.assertIsNotNone(lead.tg_opted_in_at)
        payload = self.bot_calls()[0].kwargs['json']
        self.assertEqual(payload['chat_id'], 555)
        self.assertIn('Cześć Anna!', payload['text'])
        self.assertIn('inline_keyboard', payload['reply_markup'])

    def test_start_greets_in_lead_language(self) -> None:
        lead = make_lead(language='ru')
        config = SiteConfiguration.get_solo()
        config.tg_greeting_ru = 'Привет, {name}!'
        config.save()
        telegram_bot.handle_start(lead, chat_id=556)
        text = self.bot_calls()[0].kwargs['json']['text']
        self.assertIn('Привет, Jan!', text)

    def test_second_chat_does_not_rebind_or_leak_name(self) -> None:
        lead = make_lead(name='Tajny')
        telegram_bot.handle_start(lead, chat_id=555)
        telegram_bot.handle_start(lead, chat_id=999)
        lead.refresh_from_db()
        # привязка не сменилась, персональные данные второму чату не ушли
        self.assertEqual(lead.tg_chat_id, 555)
        last = self.bot_calls()[-1].kwargs['json']['text']
        self.assertIn('innego czatu', last)
        self.assertNotIn('Tajny', last)


class ServiceKeyboardTest(BotTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.first = Service.objects.create(
            name='Okna', slug='okna', base_price=50, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=30, is_active=True, order=1,
        )
        self.first.name_ru = 'Окна'
        self.first.save()
        Service.objects.create(
            name='Standard', slug='std', base_price=100, price_per_room=10,
            price_per_bathroom=10, base_duration_minutes=60, is_active=True, order=2,
        )
        Service.objects.create(
            name='Old', slug='old', base_price=1, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=30, is_active=False, order=0,
        )

    def test_active_only_ordered_and_translated(self) -> None:
        lead = make_lead(language='ru')
        keyboard = telegram_bot.service_keyboard(lead)
        labels = [row[0]['text'] for row in keyboard['inline_keyboard']]
        # только активные, по полю order, имя в языке лида
        self.assertEqual(labels[0], 'Окна')
        self.assertEqual(labels[1], 'Standard')
        self.assertNotIn('Old', labels)
        self.assertIn('Другая', labels[-1])


class CallbackFlowTest(BotTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()
        telegram_bot.handle_start(self.lead, chat_id=777)
        self.lead.refresh_from_db()
        self.service = Service.objects.create(
            name='Mieszkanie', slug='mieszkanie', base_price=120, price_per_room=10,
            price_per_bathroom=15, base_duration_minutes=90, is_active=True,
        )

    def test_full_chain_saves_choices_and_notifies_once(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'freq:weekly', message_id=10)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=10)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, 'done')
        self.assertEqual(self.lead.tg_choices['service'], 'Mieszkanie')
        self.assertEqual(self.lead.tg_choices['service_id'], self.service.pk)
        self.assertEqual(self.lead.tg_choices['frequency'], 'weekly')
        self.assertEqual(self.lead.tg_choices['contact'], 'call')
        self.assertEqual(self.company_notify.call_count, 1)

    def test_repeated_finish_does_not_duplicate_notification(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'freq:skip', message_id=10)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=10)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=10)
        self.assertEqual(self.company_notify.call_count, 1)

    def test_repeated_start_greets_but_never_renotifies(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=10)
        self.assertEqual(self.company_notify.call_count, 1)
        telegram_bot.handle_start(self.lead, chat_id=777)
        self.assertEqual(self.company_notify.call_count, 1)

    def test_invalid_service_callback_ignored(self) -> None:
        telegram_bot.handle_callback(self.lead, 'svc:999999', message_id=10)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, '')

    def test_invalid_frequency_ignored(self) -> None:
        telegram_bot.handle_callback(self.lead, 'freq:never', message_id=10)
        self.lead.refresh_from_db()
        self.assertNotEqual(self.lead.tg_state, 'contact')


class TextHandlingTest(BotTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()
        telegram_bot.handle_start(self.lead, chat_id=888)
        self.lead.refresh_from_db()
        Service.objects.create(
            name='Std', slug='std-t', base_price=90, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=60, is_active=True,
        )

    def _last_bot_payload(self) -> dict:
        return self.bot_calls()[-1].kwargs['json']

    def test_text_without_binding_is_ignored(self) -> None:
        stranger = make_lead(name='Stranger')
        calls_before = len(self.bot_calls())  # приветствие из setUp
        telegram_bot.handle_text(stranger, 'hello')
        self.assertEqual(len(self.bot_calls()), calls_before)

    def test_price_keyword_shows_min_base_price_and_calculator(self) -> None:
        telegram_bot.handle_text(self.lead, 'Jaka jest cena?')
        payload = self._last_bot_payload()
        self.assertIn('90', payload['text'])
        button = payload['reply_markup']['inline_keyboard'][0][0]
        self.assertTrue(button['url'].endswith('#calculator-section'))
        # менеджеры видят и вопрос, и ответ бота (зеркало диалога)
        self.assertEqual(self.company_notify.call_count, 2)
        self.assertIn('пишет в боте', self.company_notify.call_args_list[0][0][0])
        self.assertIn('Бот ответил', self.company_notify.call_args_list[1][0][0])

    def test_date_and_hours_keywords(self) -> None:
        telegram_bot.handle_text(self.lead, 'kiedy termin?')
        self.assertIn('kalkulator', self._last_bot_payload()['text'].lower())
        telegram_bot.handle_text(self.lead, 'w jakich godzinach pracujecie')
        self.assertIn('+48 781 628 269', self._last_bot_payload()['text'])

    def test_unknown_text_gets_default_autoreply(self) -> None:
        config = SiteConfiguration.get_solo()
        config.tg_autoreply_pl = 'Domyślna odpowiedź'
        config.save()
        telegram_bot.handle_text(self.lead, 'blablabla')
        self.assertIn('Domyślna odpowiedź', self._last_bot_payload()['text'])

    def test_user_text_is_escaped_in_forward(self) -> None:
        telegram_bot.handle_text(self.lead, '<script>alert(1)</script>')
        # первый вызов — пересылка сообщения лида, второй — зеркало ответа
        forwarded = self.company_notify.call_args_list[0][0][0]
        self.assertNotIn('<script>', forwarded)
        self.assertIn('&lt;script&gt;', forwarded)
        for call in self.company_notify.call_args_list:
            self.assertNotIn('<script>', call[0][0])


class ThrottleTest(BotTestCase):
    def test_updates_above_limit_are_dropped_with_one_notice(self) -> None:
        lead = make_lead()
        telegram_bot.handle_start(lead, chat_id=1000)
        calls_after_start = len(self.bot_calls())
        # handle_start уже съел одну ячейку лимита: обработается LIMIT-1
        # текстов, последний сбрасывается и шлёт ОДНО предупреждение
        for _ in range(telegram_bot.THROTTLE_LIMIT_PER_MINUTE):
            telegram_bot.handle_text(lead, 'jaka cena?')
        self.assertEqual(
            len(self.bot_calls()),
            calls_after_start + telegram_bot.THROTTLE_LIMIT_PER_MINUTE,
        )
        texts = [c.kwargs['json']['text'] for c in self.bot_calls()]
        self.assertEqual(texts.count('✍️ Piszesz bardzo szybko! Odczekaj chwilę '
                                     'i napisz ponownie — zaraz odpowiemy.'), 1)

    def test_notice_is_sent_once_per_window(self) -> None:
        lead = make_lead()
        telegram_bot.handle_start(lead, chat_id=1001)
        notices_before = [
            c for c in self.bot_calls()
            if 'Piszesz bardzo szybko' in c.kwargs['json']['text']
        ]
        self.assertEqual(len(notices_before), 0)
        # гнали действия за лимит ещё трижды — предупреждение одно на окно
        for _ in range(telegram_bot.THROTTLE_LIMIT_PER_MINUTE + 2):
            telegram_bot.handle_text(lead, 'jaka cena?')
        notices = [
            c for c in self.bot_calls()
            if 'Piszesz bardzo szybko' in c.kwargs['json']['text']
        ]
        self.assertEqual(len(notices), 1)


class BlockedBotTest(BotTestCase):
    def test_403_marks_lead_blocked_and_stops_sending(self) -> None:
        lead = make_lead()
        telegram_bot.handle_start(lead, chat_id=321)
        self.bot_post.return_value = error_response(
            403, {'ok': False, 'error_code': 403,
                  'description': 'Forbidden: bot was blocked by the user'})
        telegram_bot.handle_text(lead, 'hello')
        lead.refresh_from_db()
        self.assertEqual(lead.tg_state, 'blocked')
        calls_before = len(self.bot_calls())
        telegram_bot.handle_text(lead, 'hello again')
        self.assertEqual(len(self.bot_calls()), calls_before)


class EditFallbackTest(BotTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()
        telegram_bot.handle_start(self.lead, chat_id=400)
        self.service = Service.objects.create(
            name='Std', slug='std-edit', base_price=90, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=60, is_active=True,
        )

    def test_missing_message_falls_back_to_send(self) -> None:
        self.bot_post.return_value = error_response(
            400, {'ok': False, 'error_code': 400,
                  'description': 'Bad Request: message to edit not found'})
        calls_before = len(self.bot_calls())
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=99)
        # провалившаяся правка + новое сообщение с кнопками частоты
        self.assertEqual(len(self.bot_calls()), calls_before + 2)
        payload = self.bot_calls()[-1].kwargs['json']
        self.assertIn('Jak często', payload['text'])
        self.assertIn('inline_keyboard', payload['reply_markup'])

    def test_not_modified_error_sends_nothing_new(self) -> None:
        self.bot_post.return_value = error_response(
            400, {'ok': False, 'error_code': 400,
                  'description': 'Bad Request: message is not modified'})
        calls_before = len(self.bot_calls())
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=99)
        # только сама правка, без дубля сообщения
        self.assertEqual(len(self.bot_calls()), calls_before + 1)


class FaqAndSmarterRepliesTest(BotTestCase):
    """Ответы Анны (BotFaq) главнее встроенных; цены знают названную услугу;
    приветствие возвращает лида в воронку."""

    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()
        telegram_bot.handle_start(self.lead, chat_id=900)
        self.lead.refresh_from_db()
        self.office = Service.objects.create(
            name='Biuro', slug='biuro-faq', base_price=200, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=90, is_active=True,
        )

    def _last_payload(self) -> dict:
        return self.bot_calls()[-1].kwargs['json']

    def test_seeded_faqs_present(self) -> None:
        # миграция-посев заполнила вопросы-ответы из фактов сайта
        self.assertGreaterEqual(BotFaq.objects.filter(is_active=True).count(), 5)

    def test_faq_answer_wins_and_falls_back_to_polish(self) -> None:
        BotFaq.objects.create(
            name='Цены Анны', patterns='cena, цена',
            answer_pl='Mój własny cennik', answer_ru='',
        )
        self.lead.language = 'ru'
        self.lead.save(update_fields=['language'])
        telegram_bot.handle_text(self.lead, 'Jaka jest cena?')
        # триггер сработал, пустой ru-ответ откатился к pl
        self.assertIn('Mój własny cennik', self._last_payload()['text'])
        # менеджеры видят и вопрос, и зеркальный ответ Анны
        self.assertEqual(self.company_notify.call_count, 2)
        self.assertIn('Mój własny cennik',
                      self.company_notify.call_args_list[1][0][0])

    def test_service_named_price_answer(self) -> None:
        telegram_bot.handle_text(self.lead, 'Ile kosztuje biuro?')
        # названная услуга → её базовая цена, факт из БД
        self.assertIn('200', self._last_payload()['text'])
        self.assertIn('Biuro', self._last_payload()['text'])

    def test_unnamed_price_shows_min_base_price(self) -> None:
        telegram_bot.handle_text(self.lead, 'Jaka cena?')
        self.assertIn('200', self._last_payload()['text'])

    def test_greeting_reopens_funnel(self) -> None:
        telegram_bot.handle_text(self.lead, 'Dzień dobry!')
        payload = self._last_payload()
        self.assertIn('Wybierz usługę', payload['text'])
        # кнопки услуг вернулись
        self.assertIn(f'svc:{self.office.pk}', str(payload['reply_markup']))


@override_settings(TG_AI_REPLY_ENABLED=True, TG_AI_API_KEY='test-ai-key',
                   TG_AI_MODEL='gemini-test')
class AiReplyTest(BotTestCase):
    """Длинный хвост: ИИ отвечает только по фактам сайта; любой сбой →
    умный дефолт с кнопками-подсказками, лид не остаётся без ответа."""

    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()
        telegram_bot.handle_start(self.lead, chat_id=950)
        self.lead.refresh_from_db()
        self.office = Service.objects.create(
            name='Biuro', slug='biuro-ai', base_price=250, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=90, is_active=True,
        )

    def _gemini_ok(self, text: str) -> mock.Mock:
        response = mock.Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {
            'candidates': [{'content': {'parts': [{'text': text}]}}],
        }
        return response

    def test_ai_answer_sent_with_facts_only_prompt(self) -> None:
        with mock.patch('core.ai_reply.requests.post',
                        return_value=self._gemini_ok('Odpowiedź z faktów.')) as ai_post:
            telegram_bot.handle_text(self.lead, 'Czy sprzątacie biura w weekend?')
        # ai_reply и telegram_bot делят один requests-модуль: во время патча
        # сообщения бота записываются в ЭТОТ мок — вытягиваем их оттуда
        chat_payloads = [c.kwargs['json'] for c in ai_post.call_args_list
                         if c.kwargs['json'].get('chat_id') == 950]
        self.assertTrue(chat_payloads)
        self.assertIn('Odpowiedź z faktów.', chat_payloads[-1]['text'])
        prompt_calls = [c for c in ai_post.call_args_list
                        if 'generativelanguage' in c.args[0]]
        prompt = prompt_calls[0].kwargs['json']['system_instruction']['parts'][0]['text']
        # промпт несёт факты (услуга+цена), но НЕ персональные данные лида
        self.assertIn('Biuro', prompt)
        self.assertIn('250', prompt)
        self.assertNotIn('jan@example.com', prompt)
        self.assertNotIn('+48123123123', prompt)
        # менеджеры видят и вопрос, и ответ ИИ (зеркало диалога)
        self.assertEqual(self.company_notify.call_count, 2)
        self.assertIn('Odpowiedź z faktów.',
                      self.company_notify.call_args_list[1][0][0])

    def test_ai_failure_falls_back_to_buttons(self) -> None:
        with mock.patch('core.ai_reply.requests.post',
                        return_value=error_response(429, {'error': {'message': 'quota'}})) as ai_post:
            telegram_bot.handle_text(self.lead, 'абракадабра совсем новая тема')
        chat_payloads = [c.kwargs['json'] for c in ai_post.call_args_list
                         if c.kwargs['json'].get('chat_id') == 950]
        self.assertTrue(chat_payloads)
        # дефолт с кнопками-подсказками: лид сам выбирает тему
        self.assertIn('ask:price', str(chat_payloads[-1]['reply_markup']))

    @override_settings(TG_AI_REPLY_ENABLED=False)
    def test_ai_disabled_means_default_with_buttons(self) -> None:
        telegram_bot.handle_text(self.lead, 'совсем другая тема')
        payload = self.bot_calls()[-1].kwargs['json']
        self.assertIn('ask:service', str(payload['reply_markup']))

    def test_ask_price_button_answers_min_price(self) -> None:
        telegram_bot.handle_callback(self.lead, 'ask:price', message_id=10)
        payload = self.bot_calls()[-1].kwargs['json']
        self.assertIn('250', payload['text'])

    def test_ask_service_button_reopens_funnel(self) -> None:
        telegram_bot.handle_callback(self.lead, 'ask:service', message_id=10)
        payload = self.bot_calls()[-1].kwargs['json']
        self.assertIn(f'svc:{self.office.pk}', str(payload['reply_markup']))


class NavigationTest(BotTestCase):
    """Комфорт навигации: назад/меню на каждом шаге воронки, рестарт с
    финала, повторное прохождение не дублирует уведомление менеджерам."""

    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead(name='Anna')
        telegram_bot.handle_start(self.lead, chat_id=970)
        self.lead.refresh_from_db()
        self.service = Service.objects.create(
            name='Biuro', slug='biuro-nav', base_price=300, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=90, is_active=True,
        )

    def _last_payload(self) -> dict:
        return self.bot_calls()[-1].kwargs['json']

    def test_frequency_step_has_back_and_menu(self) -> None:
        keyboard = telegram_bot.frequency_keyboard(self.lead)
        flat = str(keyboard)
        self.assertIn("'callback_data': 'back'", flat)
        self.assertIn("'callback_data': 'menu'", flat)

    def test_funnel_callbacks_are_not_mirrored(self) -> None:
        # кнопочные шаги воронки не дублируются в рабочий чат —
        # там итоговая карточка, а зеркало только у текстовых ответов
        before = self.company_notify.call_count
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'freq:weekly', message_id=10)
        self.assertEqual(self.company_notify.call_count, before)

    def test_back_from_contact_returns_to_frequency(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'freq:weekly', message_id=10)
        telegram_bot.handle_callback(self.lead, 'back', message_id=10)
        payload = self._last_payload()
        self.assertIn('Jak często', payload['text'])
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, 'frequency')

    def test_back_twice_returns_to_services(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'back', message_id=10)
        payload = self._last_payload()
        # вернулись к приветствию с именем + кнопки услуг
        self.assertIn('Anna', payload['text'])
        self.assertIn(f'svc:{self.service.pk}', str(payload['reply_markup']))
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, '')

    def test_menu_from_final_restarts_without_duplicate_notify(self) -> None:
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(self.lead, 'freq:skip', message_id=10)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=10)
        self.assertEqual(self.company_notify.call_count, 1)
        # финальное сообщение несёт кнопку рестарта
        self.assertIn("'callback_data': 'menu'", str(self._last_payload()['reply_markup']))
        # рестарт и повторное завершение — уведомление не дублируется
        telegram_bot.handle_callback(self.lead, 'menu', message_id=99)
        payload = self._last_payload()
        self.assertIn(f'svc:{self.service.pk}', str(payload['reply_markup']))
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, '')
        telegram_bot.handle_callback(self.lead, f'svc:{self.service.pk}', message_id=99)
        telegram_bot.handle_callback(self.lead, 'call:yes', message_id=99)
        self.assertEqual(self.company_notify.call_count, 1)


class OpenDoorTest(BotTestCase):
    """Open door: бот принимает любого, кто открыл его без заявки;
    у клиента без номера бот спрашивает телефон в чате, карточка
    менеджерам приходит после ввода номера."""

    def setUp(self) -> None:
        super().setUp()
        self.service = Service.objects.create(
            name='Biuro', slug='biuro-open', base_price=280, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=90, is_active=True,
        )

    def _start_update(self, chat_id: int, first_name: str = 'Maja',
                      language: str = 'pl') -> dict:
        return {'message': {
            'chat': {'id': chat_id},
            'text': '/start',
            'from': {'first_name': first_name, 'language_code': language},
        }}

    def test_start_without_token_creates_bot_lead_in_profile_language(self) -> None:
        telegram_bot.handle_update(self._start_update(601, 'Maja', 'ru'))
        lead = Lead.objects.get(source='bot', tg_chat_id=601)
        self.assertEqual(lead.name, 'Maja')
        self.assertEqual(lead.language, 'ru')
        # приветствие walk-in, без «мы получили заявку»
        payload = self.bot_calls()[0].kwargs['json']
        self.assertIn('Maja', payload['text'])
        self.assertIn('inline_keyboard', payload['reply_markup'])

    def test_repeated_start_reuses_the_same_card(self) -> None:
        telegram_bot.handle_update(self._start_update(602, 'Maja'))
        telegram_bot.handle_update(self._start_update(602, 'Maja'))
        self.assertEqual(Lead.objects.filter(tg_chat_id=602).count(), 1)

    def test_known_chat_without_token_reopens_own_funnel(self) -> None:
        # клиент с заявкой открыл бота из поиска, без ссылки: узнаём по чату
        lead = make_lead(name='Jan')
        telegram_bot.handle_start(lead, chat_id=603)
        telegram_bot.handle_update(self._start_update(603, 'Jan'))
        self.assertEqual(Lead.objects.filter(tg_chat_id=603).count(), 1)
        # и его перегостили по его карточке, не заведя дубль
        self.assertEqual(Lead.objects.get(tg_chat_id=603).pk, lead.pk)

    def test_phone_capture_completes_funnel(self) -> None:
        telegram_bot.handle_update(self._start_update(604, 'Maja'))
        lead = Lead.objects.get(tg_chat_id=604)
        telegram_bot.handle_callback(lead, f'svc:{self.service.pk}', message_id=10)
        telegram_bot.handle_callback(lead, 'freq:weekly', message_id=10)
        # звонок без номера: бот просит телефон, менеджеры видят заметку
        telegram_bot.handle_callback(lead, 'call:yes', message_id=10)
        lead.refresh_from_db()
        self.assertEqual(lead.tg_state, 'await_phone')
        self.assertIn('номера пока нет', self.company_notify.call_args[0][0])
        # сообщение с номером → телефон сохранён, воронка завершена, карточка пришла
        telegram_bot.handle_text(lead, '600 100 200')
        lead.refresh_from_db()
        self.assertEqual(lead.phone, '600100200')
        self.assertEqual(lead.tg_state, 'done')
        self.assertIn('прошёл воронку', self.company_notify.call_args[0][0])

    def test_non_phone_text_in_await_state_keeps_ladder(self) -> None:
        telegram_bot.handle_update(self._start_update(605, 'Maja'))
        lead = Lead.objects.get(tg_chat_id=605)
        telegram_bot.handle_callback(lead, 'call:yes', message_id=10)
        lead.refresh_from_db()
        # вопрос вместо номера — обычный ответ про цену, состояние сохраняется
        telegram_bot.handle_text(lead, 'jaka cena?')
        lead.refresh_from_db()
        self.assertEqual(lead.tg_state, 'await_phone')
        self.assertIn('280', self.bot_calls()[-1].kwargs['json']['text'])
        # номер следующим сообщением всё ещё принимается
        telegram_bot.handle_text(lead, '+48 600 100 200')
        lead.refresh_from_db()
        self.assertEqual(lead.phone, '+48600100200')


WEBHOOK_SECRET = 'test-secret'


@override_settings(TELEGRAM_WEBHOOK_SECRET=WEBHOOK_SECRET)
class WebhookTest(BotTestCase):
    """telegram_webhook: secret сверен до обработки; сбой не меняет ответ 200."""

    def setUp(self) -> None:
        super().setUp()
        self.lead = make_lead()

    def _post_update(self, update: dict, secret: str = WEBHOOK_SECRET):
        return self.client.post(
            '/telegram/webhook/',
            data=json.dumps(update),
            content_type='application/json',
            headers={'X-Telegram-Bot-Api-Secret-Token': secret},
        )

    def test_wrong_secret_is_forbidden(self) -> None:
        response = self._post_update({}, secret='evil')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.bot_calls()), 0)

    def test_unset_secret_is_service_unavailable(self) -> None:
        # незакрытый webhook не должен принимать чужие updates
        with override_settings(TELEGRAM_WEBHOOK_SECRET=''):
            response = self._post_update({})
        self.assertEqual(response.status_code, 503)

    def test_non_post_rejected(self) -> None:
        response = self.client.get('/telegram/webhook/')
        self.assertEqual(response.status_code, 405)

    def test_garbage_body_answered_200_without_processing(self) -> None:
        response = self.client.post(
            '/telegram/webhook/',
            data='not-json',
            content_type='application/json',
            headers={'X-Telegram-Bot-Api-Secret-Token': WEBHOOK_SECRET},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.bot_calls()), 0)

    def test_start_binds_lead_and_greets(self) -> None:
        update = {'message': {'chat': {'id': 555}, 'text': f'/start {self.lead.tg_token}'}}
        response = self._post_update(update)
        self.assertEqual(response.status_code, 200)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_chat_id, 555)
        self.assertIn('Jan', self.bot_calls()[0].kwargs['json']['text'])

    def test_start_with_unknown_token_creates_walk_in_lead(self) -> None:
        # устаревшая/чужая ссылка не разворачивает человека: заводим карточку
        update = {'message': {'chat': {'id': 666}, 'text': '/start no-such-token',
                              'from': {'first_name': 'Maja', 'language_code': 'pl'}}}
        response = self._post_update(update)
        self.assertEqual(response.status_code, 200)
        lead = Lead.objects.get(source='bot', tg_chat_id=666)
        text = self.bot_calls()[0].kwargs['json']['text']
        self.assertIn('Maja', text)
        self.assertNotIn('Jan', text)

    def test_start_without_profile_name_gets_neutral_reply(self) -> None:
        # вырожденный случай: Telegram не отдал имя профиля
        update = {'message': {'chat': {'id': 667}, 'text': '/start',
                              'from': {}}}
        response = self._post_update(update)
        self.assertEqual(response.status_code, 200)
        text = self.bot_calls()[0].kwargs['json']['text']
        self.assertIn('goldclean2026.pl', text)
        self.assertFalse(Lead.objects.filter(tg_chat_id=667).exists())

    def test_unknown_text_chat_gets_neutral_reply(self) -> None:
        update = {'message': {'chat': {'id': 777}, 'text': 'hello?'}}
        response = self._post_update(update)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.bot_calls()), 1)

    def test_callback_processed_and_answered(self) -> None:
        telegram_bot.handle_start(self.lead, chat_id=555)
        self.lead.refresh_from_db()
        service = Service.objects.create(
            name='Std', slug='std-wh', base_price=90, price_per_room=0,
            price_per_bathroom=0, base_duration_minutes=60, is_active=True,
        )
        update = {'callback_query': {
            'id': 'cbq1',
            'data': f'svc:{service.pk}',
            'message': {'chat': {'id': 555}, 'message_id': 42},
        }}
        response = self._post_update(update)
        self.assertEqual(response.status_code, 200)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.tg_state, 'frequency')
        called_methods = [c.args[0].rsplit('/', 1)[-1] for c in self.bot_calls()]
        # кнопка у лида не должна «крутиться» вечно
        self.assertIn('answerCallbackQuery', called_methods)
        self.assertIn('editMessageText', called_methods)
        # ответ кнопке уходит ДО обработки: лид не ждёт DB и editMessageText
        self.assertLess(
            called_methods.index('answerCallbackQuery'),
            called_methods.index('editMessageText'),
        )


class SetupWebhookCommandTest(TestCase):
    def test_refuses_to_run_in_debug(self) -> None:
        # локальная защита: DEBUG=True не должен дёргать живой Bot API
        with override_settings(DEBUG=True):
            with self.assertRaises(CommandError):
                call_command('setup_telegram_webhook', stdout=StringIO())
