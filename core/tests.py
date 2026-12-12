# ПУТЬ: core/tests.py
# КОНТЕКСТ: лимиты проверяем на LocMem-кэше, чтобы не зависеть от БД-таблицы
# и не мешать другим тестам, и с чистыми счётчиками в setUp.

import json
import re
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.cache import caches
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.utils import translation

from core.models import Lead, SiteConfiguration
from core.outreach import maybe_send_instagram_optin_email
from core.ratelimit_keys import client_ip
from core.telegram_bot import forward_lead_text
from django.contrib.auth.models import User
from products.models import Service

RATELIMIT_TEST_SETTINGS = dict(
    RATELIMIT_ENABLE=True,
    CACHES={
        'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
        'ratelimit': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
    },
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)


@override_settings(**RATELIMIT_TEST_SETTINGS)
class RateLimitTest(TestCase):
    def setUp(self):
        caches['ratelimit'].clear()

    def test_lead_form_returns_429_after_limit(self):
        payload = json.dumps({
            'name': 'Jan',
            'phone': '+48123123123',
            'email': 'jan@example.com',
            'message': '',
        })
        for _ in range(3):
            response = self.client.post('/pl/submit-lead/', payload, content_type='application/json')
            self.assertEqual(response.status_code, 200)
        response = self.client.post('/pl/submit-lead/', payload, content_type='application/json')
        self.assertEqual(response.status_code, 429)

    def test_calculator_returns_429_after_limit(self):
        service = Service.objects.create(
            name='Standard', slug='standard', base_price=100, price_per_room=10,
            price_per_bathroom=10, base_duration_minutes=60, is_active=True,
        )
        payload = json.dumps({
            'service_id': service.id, 'rooms': 2, 'bathrooms': 1, 'frequency': 'one_time',
        })
        for _ in range(30):
            response = self.client.post('/pl/calculate/', payload, content_type='application/json')
            self.assertEqual(response.status_code, 200)
        response = self.client.post('/pl/calculate/', payload, content_type='application/json')
        self.assertEqual(response.status_code, 429)


@override_settings(**RATELIMIT_TEST_SETTINGS)
class SubscriptionDiscountAuthTest(TestCase):
    """Скидки за регулярность — только для зарегистрированных клиентов;
    аноним платит как за разовый визит, даже если прислал frequency=weekly."""

    def setUp(self) -> None:
        caches['ratelimit'].clear()
        self.service = Service.objects.create(
            name='Standard', slug='std-disc', base_price=100, price_per_room=10,
            price_per_bathroom=10, base_duration_minutes=60, is_active=True,
        )

    def _total(self, frequency: str) -> float:
        response = self.client.post(
            '/pl/calculate/',
            json.dumps({'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1, 'frequency': frequency}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        return response.json()['total_price']

    def test_anonymous_gets_no_subscription_discount(self) -> None:
        self.assertEqual(self._total('one_time'), self._total('weekly'))

    def test_registered_client_gets_subscription_discount(self) -> None:
        User.objects.create_user(username='client', password='secret123')
        self.client.login(username='client', password='secret123')
        self.assertLess(self._total('weekly'), self._total('one_time'))


class ClientIpKeyTest(TestCase):
    def test_forwarded_for_wins_over_remote_addr(self):
        request = RequestFactory().get(
            '/',
            HTTP_X_FORWARDED_FOR='203.0.113.7, 10.0.0.1',
            REMOTE_ADDR='10.0.0.2',
        )
        self.assertEqual(client_ip(None, request), '203.0.113.7')

    def test_remote_addr_used_without_proxy(self):
        request = RequestFactory().get('/', REMOTE_ADDR='198.51.100.9')
        self.assertEqual(client_ip(None, request), '198.51.100.9')


@override_settings(**RATELIMIT_TEST_SETTINGS)
class LeadValidationTest(TestCase):
    def setUp(self):
        caches['ratelimit'].clear()

    def _post(self, **overrides):
        payload = {
            'name': 'Jan',
            'phone': '+48123123123',
            'email': 'jan@example.com',
            'message': '',
        }
        payload.update(overrides)
        return self.client.post(
            '/pl/submit-lead/', json.dumps(payload), content_type='application/json'
        )

    def test_invalid_email_rejected(self):
        self.assertEqual(self._post(email='not-an-email').status_code, 400)

    def test_overlong_message_rejected(self):
        self.assertEqual(self._post(message='x' * 2001).status_code, 400)

    def test_html_escaped_in_admin_email(self):
        response = self._post(name='<script>alert(1)</script>')
        self.assertEqual(response.status_code, 200)
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertNotIn('<script>', html_body)
        self.assertIn('&lt;script&gt;', html_body)


@override_settings(**RATELIMIT_TEST_SETTINGS)
class CalculatorBoundsTest(TestCase):
    def setUp(self):
        caches['ratelimit'].clear()
        self.sqm_service = Service.objects.create(
            name='Sqm', slug='sqm', base_price=Decimal('50'), price_per_room=Decimal('0'),
            price_per_bathroom=Decimal('0'), base_duration_minutes=60, is_active=True,
            is_sqm_based=True, price_per_sqm=Decimal('2'),
        )
        self.room_service = Service.objects.create(
            name='Rooms', slug='rooms', base_price=Decimal('100'), price_per_room=Decimal('10'),
            price_per_bathroom=Decimal('10'), base_duration_minutes=60, is_active=True,
        )

    def _post(self, payload):
        return self.client.post(
            '/pl/calculate/', json.dumps(payload), content_type='application/json'
        )

    def test_negative_sqm_rejected(self):
        response = self._post({'service_id': self.sqm_service.id, 'sqm': -5})
        self.assertEqual(response.status_code, 400)

    def test_huge_sqm_rejected(self):
        response = self._post({'service_id': self.sqm_service.id, 'sqm': 10001})
        self.assertEqual(response.status_code, 400)

    def test_zero_rooms_rejected(self):
        response = self._post({'service_id': self.room_service.id, 'rooms': 0, 'bathrooms': 1})
        self.assertEqual(response.status_code, 400)

    def test_valid_sqm_still_accepted(self):
        response = self._post({'service_id': self.sqm_service.id, 'sqm': 50})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total_price'], 150.0)


class StructuredDataTest(TestCase):
    def setUp(self) -> None:
        Service.objects.create(
            name='Standard', slug='std-jsonld', base_price=Decimal('100.00'),
            price_per_room=Decimal('10.00'), price_per_bathroom=Decimal('10.00'),
            base_duration_minutes=60, is_active=True,
        )

    def _jsonld(self) -> dict:
        html = self.client.get('/pl/').content.decode()
        match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def test_localbusiness_with_offer_price(self) -> None:
        data = self._jsonld()
        self.assertEqual(data['@type'], 'LocalBusiness')
        self.assertEqual(data['makesOffer'][0]['price'], 100.0)
        self.assertEqual(data['makesOffer'][0]['priceCurrency'], 'PLN')

    def test_price_stays_dot_decimal_under_ru_locale(self) -> None:
        with translation.override('ru'):
            data = self._jsonld()
        self.assertEqual(data['makesOffer'][0]['price'], 100.0)

    def test_closing_script_tag_escaped(self) -> None:
        Service.objects.create(
            name='</script><b>x', slug='evil-jsonld', base_price=Decimal('1.00'),
            price_per_room=Decimal('0'), price_per_bathroom=Decimal('0'),
            base_duration_minutes=60, is_active=True,
        )
        html = self.client.get('/pl/').content.decode()
        self.assertNotIn('</script><b>x', html)


class SeoHeadTest(TestCase):
    def test_xdefault_hreflang(self) -> None:
        html = self.client.get('/pl/').content.decode()
        self.assertIn('hreflang="x-default"', html)

    def test_services_title_branding(self) -> None:
        html = self.client.get('/pl/services/').content.decode()
        self.assertIn('Gold Clean', html)
        self.assertNotIn('O.L.A.', html)

    def test_robots_matches_language_prefixes(self) -> None:
        body = self.client.get('/robots.txt').content.decode()
        self.assertIn('/*/order/', body)
        self.assertIn('Sitemap:', body)
        # Google отвергает нестандартную директиву Llms-Txt как ошибку robots.txt
        self.assertNotIn('Llms-Txt:', body)

    def test_utility_pages_noindex(self) -> None:
        html = self.client.get('/pl/accounts/login/').content.decode()
        self.assertIn('content="noindex, nofollow"', html)

    def test_payment_pages_render(self) -> None:
        self.assertEqual(self.client.get('/pl/order/payment-success/').status_code, 200)
        self.assertEqual(self.client.get('/pl/order/payment-cancel/').status_code, 200)


class ConsentGateTest(TestCase):
    def test_gtm_not_loaded_before_consent(self) -> None:
        html = self.client.get('/pl/').content.decode()
        self.assertNotIn('googletagmanager.com/gtm.js', html)
        self.assertIn('js/gtm-consent.js', html)


class SitemapTest(TestCase):
    def test_sitemap_uses_real_domain_and_all_languages(self) -> None:
        body = self.client.get('/sitemap.xml').content.decode()
        self.assertIn('goldclean2026.pl/pl/', body)
        self.assertNotIn('example.com', body)
        self.assertEqual(body.count('<loc>'), 24)


class SecurityHeadersTest(TestCase):
    def test_permissions_policy_and_csp_report_only(self) -> None:
        response = self.client.get('/pl/')
        self.assertEqual(
            response.headers['Permissions-Policy'],
            'camera=(), microphone=(), geolocation=(), payment=()',
        )
        self.assertIn("default-src 'self'", response.headers['Content-Security-Policy-Report-Only'])
        self.assertNotIn('Content-Security-Policy', response.headers)

    @override_settings(CSP_ENFORCE=True)
    def test_csp_enforced_when_enabled(self) -> None:
        response = self.client.get('/pl/')
        self.assertIn("default-src 'self'", response.headers['Content-Security-Policy'])
        self.assertNotIn('Content-Security-Policy-Report-Only', response.headers)

    def test_csp_report_endpoint_accepts_report(self) -> None:
        payload = json.dumps({
            'csp-report': {'blocked-uri': 'https://evil.example/x', 'violated-directive': 'script-src'}
        })
        response = self.client.post('/csp-report/', payload, content_type='application/csp-report')
        self.assertEqual(response.status_code, 204)


class LeadTelegramFieldsTest(TestCase):
    """WP0: поля Telegram-бота на Lead и тексты бота в SiteConfiguration."""

    def test_tg_token_unique_and_generated(self) -> None:
        leads = [
            Lead.objects.create(
                name=f'L{i}', phone=f'+48123{i:06d}', email=f'l{i}@example.com'
            )
            for i in range(50)
        ]
        tokens = {lead.tg_token for lead in leads}
        # Токен выдаётся при создании и уникален у каждого лида
        self.assertEqual(len(tokens), 50)
        self.assertTrue(all(lead.tg_token and len(lead.tg_token) <= 32 for lead in leads))

    def test_language_defaults_to_polish(self) -> None:
        lead = Lead.objects.create(name='Jan', phone='+48123123123', email='jan@example.com')
        self.assertEqual(lead.language, 'pl')

    def test_bot_copy_defaults_present_for_all_languages(self) -> None:
        config = SiteConfiguration.get_solo()
        for lang in ('pl', 'en', 'ru', 'uk'):
            self.assertIn('{name}', getattr(config, f'tg_greeting_{lang}'))
            self.assertTrue(getattr(config, f'tg_autoreply_{lang}').strip())


@override_settings(**RATELIMIT_TEST_SETTINGS, TELEGRAM_BOT_USERNAME='goldclean_test_bot')
class LeadTelegramResponseTest(TestCase):
    """WP3: ответ формы содержит lead_id + telegram_url; язык страницы
    пишется в Lead; письмо подтверждения несёт ту же ссылку."""

    def setUp(self) -> None:
        caches['ratelimit'].clear()

    def _post(self, url: str = '/pl/submit-lead/'):
        payload = json.dumps({
            'name': 'Jan', 'phone': '+48123123123',
            'email': 'jan@example.com', 'message': '',
        })
        return self.client.post(url, payload, content_type='application/json')

    def test_response_and_email_carry_token_link(self) -> None:
        response = self._post()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        lead = Lead.objects.get(pk=data['lead_id'])
        expected = f'https://t.me/goldclean_test_bot?start={lead.tg_token}'
        self.assertEqual(data['telegram_url'], expected)
        self.assertEqual(lead.language, 'pl')
        # письмо-подтверждение (последнее в outbox) несёт ту же ссылку
        client_mail = mail.outbox[-1]
        self.assertEqual(client_mail.to, ['jan@example.com'])
        self.assertIn(expected, client_mail.body)

    def test_russian_page_stores_russian_language(self) -> None:
        response = self._post('/ru/submit-lead/')
        lead = Lead.objects.get(pk=response.json()['lead_id'])
        self.assertEqual(lead.language, 'ru')
        # письмо тоже на языке заявки
        client_mail = mail.outbox[-1]
        self.assertIn('Продолжите в Telegram:', client_mail.body)

    @override_settings(TELEGRAM_BOT_USERNAME='')
    def test_no_username_means_no_url_and_no_button(self) -> None:
        response = self._post()
        data = response.json()
        self.assertEqual(data['telegram_url'], '')
        client_mail = mail.outbox[-1]
        self.assertNotIn('t.me/', client_mail.body)


class LeadAttributionCaptureTest(TestCase):
    """Калькуляторная ссылка бота несёт ?lead=<токен>: главная запоминает
    лида в сессии, чтобы заказ потом отметил его карточку."""

    def test_valid_token_stored_in_session(self) -> None:
        lead = Lead.objects.create(name='Anna', phone='+48123123123',
                                   email='anna@example.com')
        response = self.client.get(f'/pl/?lead={lead.tg_token}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('lead_id'), lead.pk)

    def test_garbage_token_ignored(self) -> None:
        response = self.client.get('/pl/?lead=no-such-token')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('lead_id', self.client.session)

    def test_calculator_url_carries_token(self) -> None:
        from core.telegram_bot import calculator_url
        lead = Lead.objects.create(name='Anna', phone='+48123123123',
                                   email='anna@example.com', language='ru')
        url = calculator_url(lead)
        # атрибуция: параметр до якоря, сервер его видит
        self.assertIn(f'?lead={lead.tg_token}#calculator-section', url)


class InstagramOptinEmailTest(TestCase):
    """WP4: письмо с Telegram-ссылкой лидам из Instagram-синка."""

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                       TG_LEAD_EMAIL_ENABLED=False)
    def test_flag_off_sends_nothing(self) -> None:
        lead = Lead.objects.create(name='Anna', phone='+48123123123',
                                   email='anna@example.com')
        maybe_send_instagram_optin_email(lead)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                       TELEGRAM_BOT_USERNAME='goldclean_test_bot')
    def test_flag_on_sends_polish_email_with_link(self) -> None:
        lead = Lead.objects.create(name='Anna', phone='+48123123123',
                                   email='anna@example.com')
        maybe_send_instagram_optin_email(lead)
        self.assertEqual(len(mail.outbox), 1)
        # язык лида из Instagram — польский по умолчанию
        self.assertIn('Chcesz szybszej odpowiedzi?', mail.outbox[0].body)
        self.assertIn(f'https://t.me/goldclean_test_bot?start={lead.tg_token}',
                      mail.outbox[0].body)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_invalid_email_is_skipped(self) -> None:
        # .create() не валидирует поле, мусорный адрес отсекает отправка
        lead = Lead.objects.create(name='X', phone='+48123123123', email='not-an-email')
        maybe_send_instagram_optin_email(lead)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(**RATELIMIT_TEST_SETTINGS)
class AdminHardeningTest(TestCase):
    """Панель живёт на ADMIN_URL_PATH (по умолчанию /admin/);
    логин ограничен: 10 POST за 5 минут на IP."""

    def setUp(self) -> None:
        caches['ratelimit'].clear()

    def test_default_admin_path_still_works(self) -> None:
        # локально, без env, панель остаётся на дефолтном пути
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)

    def test_admin_path_follows_setting(self) -> None:
        # urlconf строится при старте процесса (env читается на проде при
        # буте), а все ССЛКИ читают настройку в момент вызова — их и проверяем
        from core.utils import admin_path
        with override_settings(ADMIN_URL_PATH='gc-manage'):
            self.assertEqual(admin_path('core/lead/7/change/'),
                             '/gc-manage/core/lead/7/change/')
            self.assertEqual(admin_path(), '/gc-manage/')
        # без env — дефолт
        self.assertEqual(admin_path('orders/order/'), '/admin/orders/order/')

    def test_login_throttle_blocks_eleventh_attempt(self) -> None:
        for _ in range(10):
            response = self.client.post('/admin/login/',
                                        {'username': 'bot', 'password': 'x'})
            self.assertEqual(response.status_code, 200)
        blocked = self.client.post('/admin/login/',
                                   {'username': 'bot', 'password': 'x'})
        self.assertEqual(blocked.status_code, 429)

    def test_login_page_gets_are_not_counted(self) -> None:
        for _ in range(20):
            self.client.get('/admin/login/')
        response = self.client.post('/admin/login/',
                                    {'username': 'bot', 'password': 'x'})
        self.assertEqual(response.status_code, 200)

    def test_admin_path_setting_sanitizes_fragments(self) -> None:
        # '#' — фрагмент URL: браузер не отправит его серверу, слово с ним
        # делало бы панель недостижимой — настройки чистят его в дефис
        from config.settings import _sanitize_admin_path
        self.assertEqual(_sanitize_admin_path('sweep-and-earn#48'),
                         'sweep-and-earn-48')
        self.assertEqual(_sanitize_admin_path(''), 'admin')
        self.assertEqual(_sanitize_admin_path('/ok word?/'), 'ok-word')

    def test_bot_messages_use_admin_path(self) -> None:
        # CRM-ссылки в Telegram следуют приватному пути панели
        with override_settings(ADMIN_URL_PATH='gc-manage'):
            lead = Lead.objects.create(name='Jan', phone='+48123123123',
                                       email='jan@example.com')
            with mock.patch('core.telegram_bot.send_telegram') as notify:
                forward_lead_text(lead, 'witam')
                self.assertIn('/gc-manage/core/lead/', notify.call_args[0][0])


class LeadAdminCopyLinkTest(TestCase):
    """Кнопка на карточке лида: личная ссылка бота — Анна вставляет её
    в переписку в любом мессенджере (Instagram/WhatsApp/Facebook)."""

    @override_settings(TELEGRAM_BOT_USERNAME='goldclean_test_bot')
    def test_button_carries_personal_bot_url(self) -> None:
        from django.contrib import admin as django_admin
        from core.admin import LeadAdmin
        lead = Lead.objects.create(name='Jan', phone='+48123123123',
                                   email='jan@example.com')
        html = LeadAdmin(Lead, django_admin.site).telegram_link_btn(lead)
        self.assertIn(f'https://t.me/goldclean_test_bot?start={lead.tg_token}', html)
        self.assertIn('prompt', html)

    def test_button_shows_hint_without_bot_username(self) -> None:
        from django.contrib import admin as django_admin
        from core.admin import LeadAdmin
        lead = Lead.objects.create(name='Jan', phone='+48123123123',
                                   email='jan@example.com')
        html = LeadAdmin(Lead, django_admin.site).telegram_link_btn(lead)
        self.assertIn('TELEGRAM_BOT_USERNAME', html)


class StaffAccountTest(TestCase):
    """Аккаунт Анны: staff без суперпользователя, ровно рабочий набор прав,
    повторный запуск обновляет права и не ломает пароль."""

    def _create_anna(self) -> None:
        with mock.patch('core.management.commands.create_staff_user.getpass') as gp:
            gp.getpass.side_effect = ['anna-pass-2026', 'anna-pass-2026']
            call_command('create_staff_user', '--username=anna',
                         stdout=StringIO())

    def test_account_created_with_exact_permissions(self) -> None:
        from django.contrib.auth import authenticate, get_user_model
        self._create_anna()
        user = get_user_model().objects.get(username='anna')
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.user_permissions.count(), 12)
        self.assertTrue(user.has_perm('core.change_botfaq'))
        self.assertTrue(user.has_perm('core.change_siteconfiguration'))
        self.assertTrue(user.has_perm('orders.change_order'))
        # пароль реально работает
        self.assertIsNotNone(authenticate(username='anna', password='anna-pass-2026'))
        # и не даёт суперпользовательских прав
        self.assertFalse(user.has_perm('auth.change_user'))

    def test_rerun_refreshes_permissions_keeps_password(self) -> None:
        from django.contrib.auth import authenticate, get_user_model
        self._create_anna()
        # снаружи кто-то добавил лишнее право и снял рабочее
        user = get_user_model().objects.get(username='anna')
        extra = get_user_model().objects.get(username='anna')
        from django.contrib.auth.models import Permission
        stray = Permission.objects.get(codename='delete_lead')
        user.user_permissions.add(stray)
        user.user_permissions.remove(
            Permission.objects.get(content_type__app_label='core', codename='view_lead'))

        with mock.patch('core.management.commands.create_staff_user.getpass') as gp:
            gp.getpass.side_effect = ['x', 'x']
            call_command('create_staff_user', '--username=anna',
                         stdout=StringIO())
        user.refresh_from_db()
        # набор вернулся к рабочему, пароль прежний
        self.assertEqual(user.user_permissions.count(), 12)
        self.assertTrue(user.has_perm('core.change_botfaq'))
        self.assertFalse(user.has_perm('core.delete_lead'))
        self.assertIsNotNone(authenticate(username='anna', password='anna-pass-2026'))
