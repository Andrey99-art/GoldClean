# ПУТЬ: core/tests.py
# КОНТЕКСТ: лимиты проверяем на LocMem-кэше, чтобы не зависеть от БД-таблицы
# и не мешать другим тестам, и с чистыми счётчиками в setUp.

import hashlib
import json
import re
from contextlib import ExitStack
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

import requests
from django.core import mail
from django.core.cache import caches
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, TestCase, override_settings
from django.utils import translation

from core.models import Lead, SiteConfiguration
from core.outreach import maybe_send_instagram_optin_email
from core.ratelimit_keys import client_ip
from core.telegram import check_telegram_token, send_telegram
from core.telegram_bot import forward_lead_text
from django.contrib.auth.models import User
from products.models import AdditionalService, Service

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

    def test_anonymous_weekly_is_coerced_to_one_time(self) -> None:
        response = self.client.post(
            '/pl/calculate/',
            json.dumps({'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1, 'frequency': 'weekly'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session['order_summary']['frequency'], 'one_time')

    def test_unknown_frequency_rejected(self) -> None:
        response = self.client.post(
            '/pl/calculate/',
            json.dumps({'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1, 'frequency': 'z' * 30}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_registered_client_gets_subscription_discount(self) -> None:
        User.objects.create_user(username='client', password='secret123')
        self.client.login(username='client', password='secret123')
        self.assertLess(self._total('weekly'), self._total('one_time'))


class ClientIpKeyTest(TestCase):
    def test_trusted_proxy_uses_rightmost_forwarded_for(self) -> None:
        request = RequestFactory().get(
            '/',
            HTTP_X_FORWARDED_FOR='203.0.113.7, 198.51.100.4',
            REMOTE_ADDR='10.0.0.2',
        )
        self.assertEqual(client_ip(None, request), '198.51.100.4')

    def test_untrusted_remote_ignores_forwarded_for(self) -> None:
        request = RequestFactory().get(
            '/',
            HTTP_X_FORWARDED_FOR='203.0.113.7',
            REMOTE_ADDR='198.51.100.9',
        )
        self.assertEqual(client_ip(None, request), '198.51.100.9')

    def test_invalid_forwarded_for_falls_back_to_remote(self) -> None:
        request = RequestFactory().get(
            '/',
            HTTP_X_FORWARDED_FOR='not-an-ip',
            REMOTE_ADDR='10.0.0.2',
        )
        self.assertEqual(client_ip(None, request), '10.0.0.2')

    def test_remote_addr_used_without_proxy(self) -> None:
        request = RequestFactory().get('/', REMOTE_ADDR='198.51.100.9')
        self.assertEqual(client_ip(None, request), '198.51.100.9')

    def test_invalid_addresses_return_empty(self) -> None:
        request = RequestFactory().get(
            '/',
            HTTP_X_FORWARDED_FOR='bad',
            REMOTE_ADDR='bad',
        )
        self.assertEqual(client_ip(None, request), '')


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

    def test_invalid_phone_rejected(self) -> None:
        self.assertEqual(self._post(phone='abc').status_code, 400)

    def test_non_string_field_rejected(self) -> None:
        self.assertEqual(self._post(name=123).status_code, 400)

    def test_newline_in_name_rejected(self) -> None:
        self.assertEqual(self._post(name='A\nBcc: x@y.com').status_code, 400)

    def test_html_escaped_in_admin_email(self):
        response = self._post(name='<script>alert(1)</script>')
        self.assertEqual(response.status_code, 200)
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertNotIn('<script>', html_body)
        self.assertIn('&lt;script&gt;', html_body)

    def test_lead_stores_utm_and_gclid_from_landing(self) -> None:
        self.client.get(
            '/pl/?utm_source=google&utm_medium=cpc&utm_campaign=warsaw_clean'
            '&utm_term=cleaning&utm_content=ad1&gclid=abc123'
        )
        response = self._post()
        self.assertEqual(response.status_code, 200)
        lead = Lead.objects.get(email='jan@example.com')
        self.assertEqual(lead.utm_source, 'google')
        self.assertEqual(lead.utm_medium, 'cpc')
        self.assertEqual(lead.utm_campaign, 'warsaw_clean')
        self.assertEqual(lead.utm_term, 'cleaning')
        self.assertEqual(lead.utm_content, 'ad1')
        self.assertEqual(lead.gclid, 'abc123')

    def test_admin_email_failure_still_saves_lead_and_notifies_telegram(self) -> None:
        with mock.patch('core.views.send_mail', side_effect=RuntimeError('SMTP down')), \
                mock.patch('core.telegram.notify_website_lead', return_value=[]) as tg_mock:
            response = self._post()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        lead = Lead.objects.get(pk=data['lead_id'])
        self.assertEqual(lead.phone, '+48123123123')
        tg_mock.assert_called_once()

    def test_optin_email_failure_does_not_block_telegram(self) -> None:
        with mock.patch('core.views.send_lead_optin_email', side_effect=RuntimeError('bad template')), \
                mock.patch('core.telegram.notify_website_lead', return_value=[]) as tg_mock:
            response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Lead.objects.filter(email='jan@example.com').exists())
        tg_mock.assert_called_once()

    def test_telegram_failure_does_not_break_submit(self) -> None:
        with mock.patch('core.telegram.notify_website_lead', side_effect=RuntimeError('api down')):
            response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertTrue(Lead.objects.filter(email='jan@example.com').exists())
        self.assertTrue(len(mail.outbox) >= 1)

    def test_all_channels_failed_returns_500(self) -> None:
        with mock.patch('core.views.send_mail', side_effect=RuntimeError('SMTP down')), \
                mock.patch('core.models.Lead.objects.create', side_effect=RuntimeError('DB down')), \
                mock.patch('core.telegram.notify_website_lead', side_effect=RuntimeError('TG down')):
            response = self._post()
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()['success'])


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

    def test_fractional_sqm_priced_proportionally(self) -> None:
        response = self._post({'service_id': self.sqm_service.id, 'sqm': 42.5})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['total_price'], 135.0)
        self.assertEqual(data['details']['sqm'], 42.5)
        self.assertEqual(self.client.session['order_summary']['sqm'], 42.5)

    def test_zero_sqm_rejected(self) -> None:
        response = self._post({'service_id': self.sqm_service.id, 'sqm': 0})
        self.assertEqual(response.status_code, 400)

    def test_sqm_above_max_rejected(self) -> None:
        response = self._post({'service_id': self.sqm_service.id, 'sqm': 501})
        self.assertEqual(response.status_code, 400)

    def test_malformed_payloads_rejected_with_400(self) -> None:
        bad_payloads = [
            [],
            {'service_id': [self.room_service.id], 'rooms': 1, 'bathrooms': 1},
            {'service_id': self.room_service.id, 'rooms': [], 'bathrooms': 1},
            {'service_id': self.room_service.id, 'rooms': 1, 'bathrooms': 1, 'additional_services': 'abc'},
            {'service_id': self.room_service.id, 'rooms': 1, 'bathrooms': 1, 'additional_services': [{}]},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                response = self._post(payload)
                self.assertEqual(response.status_code, 400)

    def test_inactive_and_window_services_rejected(self) -> None:
        inactive = Service.objects.create(
            name='Inactive', slug='inactive', base_price=Decimal('10'),
            price_per_room=Decimal('0'), price_per_bathroom=Decimal('0'),
            base_duration_minutes=60, is_active=False,
        )
        window = Service.objects.create(
            name='Windows', slug='windows', base_price=Decimal('45'),
            price_per_room=Decimal('0'), price_per_bathroom=Decimal('0'),
            base_duration_minutes=60, is_active=True, is_window_service=True,
        )
        for service in (inactive, window):
            with self.subTest(service=service.name):
                response = self._post({'service_id': service.id, 'rooms': 1, 'bathrooms': 1})
                self.assertEqual(response.status_code, 404)

    def test_inactive_additional_service_ignored(self) -> None:
        extra = AdditionalService.objects.create(
            name='Old extra', price=Decimal('30'), is_active=False,
        )
        response = self._post({
            'service_id': self.room_service.id, 'rooms': 1, 'bathrooms': 1,
            'additional_services': [{'id': extra.id, 'quantity': 1}],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total_price'], 100.0)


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
        self.assertIn('diorama-poster', data['image'])

    def test_sqm_service_offer_uses_per_sqm_price(self) -> None:
        Service.objects.create(
            name='Po remoncie', slug='sqm-jsonld', base_price=Decimal('0.00'),
            price_per_sqm=Decimal('16.00'), price_per_room=Decimal('0'),
            price_per_bathroom=Decimal('0'), base_duration_minutes=60,
            is_active=True, is_sqm_based=True,
        )
        data = self._jsonld()
        offer = next(o for o in data['makesOffer'] if o['itemOffered']['name'] == 'Po remoncie')
        self.assertEqual(offer['price'], 16.0)
        self.assertEqual(offer['priceSpecification']['@type'], 'UnitPriceSpecification')
        self.assertEqual(offer['priceSpecification']['unitCode'], 'MTK')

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

    def test_services_page_has_structured_data_and_page_og(self) -> None:
        html = self.client.get('/pl/services/').content.decode()
        self.assertIn('application/ld+json', html)
        self.assertIn('LocalBusiness', html)
        self.assertIn('property="og:site_name"', html)
        self.assertIn('name="twitter:card"', html)
        self.assertIn('diorama-poster', html)
        self.assertNotIn('property="og:title" content="Gold Clean">', html)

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

    def test_consent_mode_v2_signals_present(self) -> None:
        script = (
            Path(__file__).resolve().parent.parent / 'static' / 'js' / 'gtm-consent.js'
        ).read_text(encoding='utf-8')
        self.assertIn("'consent', 'default'", script)
        self.assertIn("ad_user_data: 'denied'", script)
        self.assertIn("ad_personalization: 'denied'", script)
        self.assertIn("'consent', 'update'", script)
        self.assertIn('acceptCookieConsent', self.client.get('/pl/').content.decode())


class SitemapTest(TestCase):
    def test_sitemap_uses_real_domain_and_all_languages(self) -> None:
        body = self.client.get('/sitemap.xml').content.decode()
        self.assertIn('goldclean2026.pl/pl/', body)
        self.assertIn('/pl/3d/', body)
        self.assertIn('/pl/privacy-policy/', body)
        self.assertNotIn('example.com', body)
        self.assertEqual(body.count('<loc>'), 36)


class SecurityHeadersTest(TestCase):
    def test_permissions_policy_and_csp_report_only(self) -> None:
        response = self.client.get('/pl/')
        self.assertEqual(
            response.headers['Permissions-Policy'],
            'camera=(), microphone=(), geolocation=(self), payment=()',
        )
        self.assertIn("default-src 'self'", response.headers['Content-Security-Policy-Report-Only'])
        self.assertIn('googleads.g.doubleclick.net', response.headers['Content-Security-Policy-Report-Only'])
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


# === ХАРДЕНИНГ СИНКА ЛИДОВ (инцидент 13-16.12.2026) ===
# Молчаливая потеря: токен был отозван в BotFather, send_telegram глотал
# ошибки, cron-лог не имел часов. Ниже — карта заголовков, контентный
# дедуп, громкие строки Telegram и heartbeat для лога.

LIVE_SHEET_HEADERS = [
    'Имя Фамилия', 'Время поступления', 'Услуга', 'Телефон', 'Email',
    'Время обработки заявки', 'Статус обработки', 'Аудитория', 'Статус заказа',
    'Комментарии (детали)', 'На какую сумму заказали', 'Кампания',
    'Группа объявлений', 'Платформа', 'Форма', 'Откуда пришел', 'Месяц',
]

# токен и чаты фиктивные: реальные обращения к Telegram замокаются
SYNC_TEST_SETTINGS = dict(
    TELEGRAM_BOT_TOKEN='test-token-not-real',
    TELEGRAM_CHAT_IDS=[111222333],
    TG_LEAD_EMAIL_ENABLED=False,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)


def sheet_row(headers: list, cells: dict) -> list:
    """Строка листа со значениями по именам заголовков."""
    row = [''] * len(headers)
    for header, value in cells.items():
        row[headers.index(header)] = value
    return row


def content_hash(name: str, phone: str, email: str, received_raw: str, service: str) -> str:
    """Контентный хеш дедупа — тот же расчёт, что в sync_leads."""
    return hashlib.sha1('|'.join([name, phone, email, received_raw, service]).encode('utf-8')).hexdigest()


class SyncLeadsCommandTest(TestCase):
    """Обвязка тестов sync_leads: Sheets API и Telegram замоканы,
    stdout/stderr — текстовые StringIO (call_command пишет текст)."""

    def setUp(self) -> None:
        mail.outbox.clear()
        self.stdout = StringIO()
        self.stderr = StringIO()
        # строка 1 листа — заголовки; данные добавляет _add_row
        self.values: list = [list(LIVE_SHEET_HEADERS)]
        self.check_mock: mock.MagicMock | None = None
        self.notify_mock: mock.MagicMock | None = None

    def _add_row(self, cells: dict) -> None:
        self.values.append(sheet_row(LIVE_SHEET_HEADERS, cells))

    def run_sync(self, dry_run: bool = False, mock_telegram: bool = True,
                 token_alive: bool = True, settings_overrides: dict | None = None) -> None:
        """Запуск команды: Sheets отдаёт self.values, Telegram замокан
        (mock_telegram=True) либо настоящий при замоканных requests."""
        with ExitStack() as stack:
            stack.enter_context(mock.patch(
                'core.management.commands.sync_leads.os.path.exists', return_value=True))
            stack.enter_context(mock.patch('core.management.commands.sync_leads.Credentials'))
            build_mock = stack.enter_context(
                mock.patch('core.management.commands.sync_leads.build'))
            if mock_telegram:
                token_result = (True, '@goldclean_test_bot') if token_alive else (False, '401 Unauthorized')
                self.check_mock = stack.enter_context(mock.patch(
                    'core.management.commands.sync_leads.check_telegram_token',
                    return_value=token_result))
                self.notify_mock = stack.enter_context(mock.patch(
                    'core.management.commands.sync_leads.notify_new_lead', return_value=[]))
            stack.enter_context(override_settings(
                **(settings_overrides or SYNC_TEST_SETTINGS)))
            build_mock.return_value.spreadsheets.return_value.values.return_value \
                .get.return_value.execute.return_value = {'values': self.values}
            args = ['--dry-run'] if dry_run else []
            call_command('sync_leads', *args, stdout=self.stdout, stderr=self.stderr)


class SyncLeadsHeadersTest(SyncLeadsCommandTest):
    """Колонки ищутся по заголовкам: сдвиг и переименование в Sheets
    раньше ломало синк молча; теперь всё либо отображается, либо падает громко."""

    def test_reordered_and_dirtied_headers_still_map(self) -> None:
        # порядок колонок другой, регистр и пробелы в заголовках «грязные»
        headers = [
            '  ПЛАТФОРМА  ', 'EMAIL', ' имя фамилия ', 'СТАТУС ЗАКАЗА', 'ТЕЛЕФОН',
            'Комментарии (детали)', 'услуга', 'Время поступления', 'Форма',
            'Группа объявлений', 'На какую сумму заказали', 'Аудитория',
            'Кампания', 'Статус обработки', 'Время обработки заявки',
        ]
        self.values = [headers, sheet_row(headers, {
            '  ПЛАТФОРМА  ': 'IG',
            'EMAIL': ' anna@example.com ',
            ' имя фамилия ': 'Anna Nowak',
            'СТАТУС ЗАКАЗА': 'В процессе',
            'ТЕЛЕФОН': '.+48123456789',
            'Комментарии (детали)': 'Kuchnia i łazienka',
            'услуга': 'General Cleaning',
            'Время поступления': '13.12.2026 09:15',
            'Форма': 'Заявка из Instagram',
            'Группа объявлений': 'Warszawa-Zachód',
            'На какую сумму заказали': '350,50 zł',
            'Аудитория': 'Kobiety 25-45',
            'Кампания': 'Leads-December',
            'Статус обработки': 'Обработана Анной',
            'Время обработки заявки': '5 мин',
        })]
        self.run_sync()

        self.assertEqual(Lead.objects.count(), 1)
        lead = Lead.objects.get()
        self.assertEqual(lead.name, 'Anna Nowak')
        # экранированный точкой '+' снимается как раньше
        self.assertEqual(lead.phone, '+48123456789')
        self.assertEqual(lead.email, 'anna@example.com')
        self.assertEqual(lead.service_name, 'General Cleaning')
        self.assertEqual(lead.platform, 'ig')
        self.assertEqual(lead.source, 'instagram')
        self.assertEqual(lead.processing_status, 'processed')
        self.assertEqual(lead.order_status, 'in_progress')
        self.assertEqual(lead.order_amount, Decimal('350.50'))
        self.assertEqual(lead.admin_notes, 'Форма: Заявка из Instagram')
        self.assertEqual(lead.sheets_row_id, 2)
        self.assertEqual(
            lead.sheets_content_hash,
            content_hash('Anna Nowak', '+48123456789', 'anna@example.com',
                         '13.12.2026 09:15', 'General Cleaning'),
        )
        self.assertEqual(lead.lead_received_at.strftime('%d.%m.%Y %H:%M'),
                         '13.12.2026 09:15')

        out = self.stdout.getvalue()
        self.assertIn('создано: 1', out)
        self.assertIn('telegram: OK', out)

    def test_missing_required_header_raises_command_error(self) -> None:
        headers = [h for h in LIVE_SHEET_HEADERS if h != 'Комментарии (детали)']
        self.values = [headers]
        with self.assertRaises(CommandError) as ctx:
            self.run_sync()
        # имя пропавшей колонки — дословно
        self.assertIn('Комментарии (детали)', str(ctx.exception))
        self.assertEqual(Lead.objects.count(), 0)
        out = self.stdout.getvalue()
        self.assertIn('Отсутствуют заголовки Google Sheets', out)
        # часы cron-лога печатаются и при отказе
        self.assertIn('⏰', out)
        self.assertIn('создано: 0', out)


class SyncLeadsDedupeTest(SyncLeadsCommandTest):
    """Дедуп двух уровней: номер строки — защита от повторного прогона,
    контентный хеш — от пересборки листа с теми же заявками."""

    def test_known_row_number_still_counts_as_row_dupe(self) -> None:
        Lead.objects.create(
            name='Jan Kowalski', phone='+48123456789', email='jan@example.com',
            sheets_row_id=2,
        )
        self._add_row({'Имя Фамилия': 'Jan Kowalski', 'Телефон': '.+48123456789',
                       'Email': 'jan@example.com',
                       'Время поступления': '01.12.2026 10:00', 'Услуга': 'General'})
        self.run_sync()
        self.assertEqual(Lead.objects.count(), 1)
        out = self.stdout.getvalue()
        self.assertIn('дубль-строка: 1', out)
        self.assertIn('создано: 0', out)

    def test_same_content_at_new_row_is_content_dupe(self) -> None:
        # прошлый прогон создал лида строкой 5; лист пересобрали, и та же
        # заявка теперь живёт строкой 9 — контент не изменился
        Lead.objects.create(
            name='Jan Kowalski', phone='+48123456789', email='jan@example.com',
            sheets_row_id=5,
            sheets_content_hash=content_hash('Jan Kowalski', '+48123456789',
                                             'jan@example.com', '01.12.2026 10:00', 'General'),
        )
        for _ in range(7):  # пустые строки 2-8
            self.values.append([])
        self._add_row({'Имя Фамилия': 'Jan Kowalski', 'Телефон': '.+48123456789',
                       'Email': 'jan@example.com',
                       'Время поступления': '01.12.2026 10:00', 'Услуга': 'General'})
        self.run_sync()
        self.assertEqual(Lead.objects.count(), 1)
        out = self.stdout.getvalue()
        self.assertIn('дубль-контент: 1', out)
        self.assertIn('дубль-строка: 0', out)

    def test_new_row_creates_lead_with_content_hash(self) -> None:
        self._add_row({'Имя Фамилия': 'Anna Nowak', 'Телефон': '+48987654321',
                       'Email': 'anna@example.com',
                       'Время поступления': '02.12.2026 11:30', 'Услуга': 'Okna'})
        self.run_sync()
        lead = Lead.objects.get()
        self.assertEqual(lead.sheets_row_id, 2)
        self.assertEqual(
            lead.sheets_content_hash,
            content_hash('Anna Nowak', '+48987654321', 'anna@example.com',
                         '02.12.2026 11:30', 'Okna'),
        )
        self.assertIn('дубль-контент: 0', self.stdout.getvalue())


class SyncLeadsTelegramTest(SyncLeadsCommandTest):
    """Громкий Telegram: мёртвый токен и неудача доставки пишутся в stdout
    (cron ведёт лог stdout'ом), run при этом продолжается."""

    def test_dead_token_warns_and_still_creates_leads(self) -> None:
        self._add_row({'Имя Фамилия': 'Jan Kowalski', 'Телефон': '+48111111111'})
        self.run_sync(token_alive=False)
        out = self.stdout.getvalue()
        self.assertIn('⚠️ Telegram-токен мёртв: 401 Unauthorized', out)
        self.assertIn('telegram: ⚠️ токен: 401 Unauthorized', out)
        # токен мёртв — но лиды всё равно попадают в CRM
        self.assertEqual(Lead.objects.count(), 1)
        # уведомление всё равно пытается уйти: неудача будет громкой
        self.notify_mock.assert_called_once()

    def test_send_401_prints_loud_line_and_heartbeat(self) -> None:
        self._add_row({'Имя Фамилия': 'Jan Kowalski', 'Телефон': '+48122222222'})
        get_ok = mock.Mock(ok=True, status_code=200)
        get_ok.json.return_value = {'ok': True, 'result': {'username': 'goldclean_bot'}}
        post_401 = mock.Mock(ok=False, status_code=401)
        post_401.text = '{"ok":false,"error_code":401,"description":"Unauthorized"}'
        post_401.json.return_value = {'description': 'Unauthorized'}
        with mock.patch('core.telegram.requests.get', return_value=get_ok), \
                mock.patch('core.telegram.requests.post', return_value=post_401):
            self.run_sync(mock_telegram=False)
        out = self.stdout.getvalue()
        self.assertIn('⚠️ Telegram: чат 111222333: 401 Unauthorized', out)
        self.assertIn('telegram: ⚠️ чат 111222333: 401 Unauthorized', out)
        self.assertEqual(Lead.objects.count(), 1)

    def test_unconfigured_telegram_printed_once_per_run(self) -> None:
        self._add_row({'Имя Фамилия': 'Jan Kowalski', 'Телефон': '+48133333333'})
        unconfigured = dict(SYNC_TEST_SETTINGS, TELEGRAM_BOT_TOKEN='', TELEGRAM_CHAT_IDS=[])
        self.run_sync(settings_overrides=unconfigured)
        out = self.stdout.getvalue()
        self.assertIn('⚠️ Telegram не настроен: TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_IDS пусты', out)
        self.assertEqual(out.count('⚠️ Telegram не настроен'), 1)
        self.assertIn('telegram: ⚠️ не настроен', out)
        # без токена getMe не дёргается вовсе
        self.check_mock.assert_not_called()
        self.assertEqual(Lead.objects.count(), 1)

    def test_sheets_failure_still_prints_heartbeat(self) -> None:
        with mock.patch('core.management.commands.sync_leads.os.path.exists', return_value=True), \
                mock.patch('core.management.commands.sync_leads.Credentials'), \
                mock.patch('core.management.commands.sync_leads.build',
                           side_effect=Exception('connection refused')), \
                mock.patch('core.management.commands.sync_leads.check_telegram_token',
                           return_value=(True, '@goldclean_test_bot')), \
                override_settings(**SYNC_TEST_SETTINGS):
            call_command('sync_leads', stdout=self.stdout, stderr=self.stderr)
        out = self.stdout.getvalue()
        self.assertIn('❌ Ошибка подключения к Google Sheets', self.stderr.getvalue())
        # heartbeat — часы cron-лога — есть и при падении Sheets
        self.assertIn('⏰', out)
        self.assertIn('строк: 0', out)
        self.assertIn('создано: 0', out)
        self.assertIn('telegram: OK', out)


class SyncLeadsDryRunTest(SyncLeadsCommandTest):
    """Контракт dry-run: дедуп считается и репортится, но ничего не
    пишется и ни Telegram, ни почта не трогаются."""

    def test_dry_run_writes_and_sends_nothing(self) -> None:
        Lead.objects.create(name='Old', phone='+48111222333', email='old@example.com',
                            sheets_row_id=2)
        self._add_row({'Имя Фамилия': 'Old', 'Телефон': '+48111222333'})  # строка 2 — дубль
        self._add_row({'Имя Фамилия': 'New', 'Телефон': '+48555666777'})  # строка 3 — создался бы
        self.run_sync(dry_run=True)
        self.assertEqual(Lead.objects.count(), 1)  # только сид, новый не записан
        self.assertEqual(len(mail.outbox), 0)
        out = self.stdout.getvalue()
        self.assertIn('[DRY RUN] Строка 3', out)
        self.assertIn('создано: 1', out)
        self.assertIn('дубль-строка: 1', out)
        # контракт: ни одного обращения к Telegram
        self.check_mock.assert_not_called()
        self.notify_mock.assert_not_called()


class CheckTelegramTokenTest(TestCase):
    """check_telegram_token: мёртвый токен опознаётся по getMe; причина
    короткая и без токена (в логах его быть не должно)."""

    def test_live_token_returns_bot_username(self) -> None:
        response = mock.Mock(ok=True, status_code=200)
        response.json.return_value = {'ok': True, 'result': {'username': 'goldclean_bot'}}
        with override_settings(TELEGRAM_BOT_TOKEN='test-token-not-real'), \
                mock.patch('core.telegram.requests.get', return_value=response):
            ok, reason = check_telegram_token()
        self.assertTrue(ok)
        self.assertEqual(reason, '@goldclean_bot')

    def test_revoked_token_reports_401(self) -> None:
        response = mock.Mock(ok=False, status_code=401)
        response.text = '{"ok":false,"error_code":401,"description":"Unauthorized"}'
        response.json.return_value = {'description': 'Unauthorized'}
        with override_settings(TELEGRAM_BOT_TOKEN='test-token-not-real'), \
                mock.patch('core.telegram.requests.get', return_value=response):
            ok, reason = check_telegram_token()
        self.assertFalse(ok)
        self.assertEqual(reason, '401 Unauthorized')

    def test_network_error_reason_carries_no_token(self) -> None:
        # str исключения requests содержит URL с токеном — причина не должна
        with override_settings(TELEGRAM_BOT_TOKEN='SECRET-TOKEN-XYZ'), \
                mock.patch('core.telegram.requests.get',
                           side_effect=requests.exceptions.ConnectionError(
                               "Max retries exceeded with url: /botSECRET-TOKEN-XYZ/getMe")):
            ok, reason = check_telegram_token()
        self.assertFalse(ok)
        self.assertEqual(reason, 'ConnectionError')
        self.assertNotIn('SECRET-TOKEN-XYZ', reason)

    def test_empty_token_short_circuits_without_request(self) -> None:
        with override_settings(TELEGRAM_BOT_TOKEN=''):
            with mock.patch('core.telegram.requests.get') as get_mock:
                ok, reason = check_telegram_token()
        self.assertFalse(ok)
        self.assertEqual(reason, 'TELEGRAM_BOT_TOKEN пуст')
        get_mock.assert_not_called()


class SendTelegramSummaryTest(TestCase):
    """send_telegram возвращает сводку доставки по каждому чату;
    существующие вызовы её игнорируют — контракт чисто добавочный."""

    def test_returns_per_chat_delivery_summary(self) -> None:
        ok_response = mock.Mock(ok=True, status_code=200)
        bad_response = mock.Mock(ok=False, status_code=401)
        bad_response.json.return_value = {'description': 'Unauthorized'}
        with override_settings(TELEGRAM_BOT_TOKEN='test-token-not-real',
                               TELEGRAM_CHAT_IDS=[111, 222]), \
                mock.patch('core.telegram.requests.post',
                           side_effect=[ok_response, bad_response]):
            summary = send_telegram('привет')
        self.assertEqual(summary, [
            (111, True, 200, ''),
            (222, False, 401, 'Unauthorized'),
        ])

    def test_unconfigured_returns_empty_without_request(self) -> None:
        with override_settings(TELEGRAM_BOT_TOKEN='', TELEGRAM_CHAT_IDS=[111]), \
                mock.patch('core.telegram.requests.post') as post_mock:
            summary = send_telegram('привет')
        self.assertEqual(summary, [])
        post_mock.assert_not_called()

    def test_transport_error_result_has_no_token(self) -> None:
        with override_settings(TELEGRAM_BOT_TOKEN='SECRET-TOKEN-XYZ',
                               TELEGRAM_CHAT_IDS=[333]), \
                mock.patch('core.telegram.requests.post',
                           side_effect=requests.exceptions.ReadTimeout(
                               'https://api.telegram.org/botSECRET-TOKEN-XYZ/sendMessage timed out')):
            summary = send_telegram('привет')
        self.assertEqual(summary, [(333, False, 0, 'ReadTimeout')])
        self.assertNotIn('SECRET-TOKEN-XYZ', str(summary))


class TrackingMarkupTest(TestCase):
    def test_popup_lead_tracks_real_form_id(self) -> None:
        html = self.client.get('/pl/').content.decode()
        self.assertIn('id="popupForm"', html)
        self.assertNotIn('lead-popup-form', html)
        self.assertIn("'generate_lead'", html)


class AnimalsModifierTest(TestCase):
    """Надбавка за животных: +сумма из Site configuration, стек с пылесосом/домом."""

    def setUp(self):
        caches['ratelimit'].clear()
        from core.models import SiteConfiguration
        self.cfg = SiteConfiguration.objects.first() or SiteConfiguration.objects.create()
        self.cfg.animals_surcharge = Decimal('30.00')
        self.cfg.save()
        self.service = Service.objects.create(
            name='Standard', slug='std-animals', base_price=Decimal('220.00'),
            price_per_room=Decimal('0.00'), price_per_bathroom=Decimal('0.00'),
            base_duration_minutes=60, is_active=True,
        )

    def _calc(self, **extra):
        payload = {'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1}
        payload.update(extra)
        return self.client.post('/pl/calculate/', json.dumps(payload), content_type='application/json')

    def test_animals_surcharge_added_and_session_flag(self):
        response = self._calc(has_animals=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('250.00'))
        self.assertEqual(response.json()['details']['animals_price'], 30.0)
        self.assertTrue(self.client.session['order_summary']['has_animals'])

    def test_animals_off_no_surcharge(self):
        response = self._calc()
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('220.00'))
        self.assertEqual(response.json()['details']['animals_price'], 0.0)
        self.assertFalse(self.client.session['order_summary']['has_animals'])

    def test_surcharge_admin_editable(self):
        self.cfg.animals_surcharge = Decimal('45.00')
        self.cfg.save()
        response = self._calc(has_animals=True)
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('265.00'))

    def test_stacks_with_vacuum_and_house(self):
        response = self._calc(has_animals=True, bring_vacuum=True, is_private_house=True)
        # (220 + 28 пылесос + 30 животные) × 1.2 дом = 333.60
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('333.60'))


class VariantServicePricingTest(TestCase):
    """Химчистка: услуга-родитель с вариантами (за штуку и за м²).
    Цена целиком из выбранных позиций; комнаты/площадь не участвуют."""

    def setUp(self):
        caches['ratelimit'].clear()
        self.service = Service.objects.create(
            name='Pranie chemiczne', slug='chem-test', base_price=Decimal('0.00'),
            price_per_room=Decimal('0.00'), price_per_bathroom=Decimal('0.00'),
            base_duration_minutes=30, is_variant_based=True, is_active=True,
        )
        self.sofa = AdditionalService.objects.create(
            name='Sofa 2-seater', parent_service=self.service, price=Decimal('220.00'),
            is_quantity_based=True, duration_minutes=90, is_active=True,
        )
        self.carpet = AdditionalService.objects.create(
            name='Carpet', parent_service=self.service, price=Decimal('16.00'),
            is_sqm_based=True, duration_minutes=60, is_active=True,
        )
        self.chair = AdditionalService.objects.create(
            name='Chair', parent_service=self.service, price=Decimal('30.00'),
            is_quantity_based=True, duration_minutes=15, is_active=True,
        )
        self.global_extra = AdditionalService.objects.create(
            name='Fridge', price=Decimal('50.00'), duration_minutes=30, is_active=True,
        )
        self.standard = Service.objects.create(
            name='Standard', slug='std-variant-test', base_price=Decimal('220.00'),
            price_per_room=Decimal('0.00'), price_per_bathroom=Decimal('0.00'),
            base_duration_minutes=60, is_active=True,
        )

    def _calc(self, payload):
        return self.client.post('/pl/calculate/', json.dumps(payload), content_type='application/json')

    def test_quantity_variants_sum_price_and_duration(self):
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [
                {'id': self.sofa.id, 'quantity': 2},
                {'id': self.chair.id, 'quantity': 4},
            ],
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(Decimal(str(data['total_price'])), Decimal('560.00'))
        # 30 база + 90×2 + 15×4 = 270 минут
        self.assertEqual(self.client.session['order_summary']['estimated_duration_minutes'], 270)
        self.assertIn('Sofa 2-seater (x2)', data['details']['variant_names'])
        self.assertEqual(data['details']['additional_services_names'], [])

    def test_sqm_variant_decimal_area_and_comma_name(self):
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [{'id': self.carpet.id, 'quantity': 1, 'sqm': 12.5}],
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(Decimal(str(data['total_price'])), Decimal('200.00'))
        self.assertIn('Carpet (12,5 m²)', data['details']['variant_names'])

    def test_global_extra_adds_to_variants(self):
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [
                {'id': self.sofa.id, 'quantity': 1},
                {'id': self.global_extra.id, 'quantity': 1},
            ],
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(Decimal(str(data['total_price'])), Decimal('270.00'))
        self.assertEqual(data['details']['variant_price'], 220.0)
        self.assertEqual(data['details']['additional_services_price'], 50.0)

    def test_no_variant_rejected(self):
        response = self._calc({'service_id': self.service.id, 'additional_services': []})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('order_summary', self.client.session)

    def test_only_global_extra_rejected(self):
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [{'id': self.global_extra.id, 'quantity': 1}],
        })
        self.assertEqual(response.status_code, 400)

    def test_sqm_below_minimum_rejected(self):
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [{'id': self.carpet.id, 'quantity': 1, 'sqm': 0.5}],
        })
        self.assertEqual(response.status_code, 400)

    def test_inactive_variant_rejected(self):
        self.sofa.is_active = False
        self.sofa.save()
        response = self._calc({
            'service_id': self.service.id,
            'additional_services': [{'id': self.sofa.id, 'quantity': 1}],
        })
        self.assertEqual(response.status_code, 400)

    def test_rooms_payload_ignored_for_variant_service(self):
        response = self._calc({
            'service_id': self.service.id, 'rooms': 10, 'bathrooms': 5,
            'additional_services': [{'id': self.sofa.id, 'quantity': 1}],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('220.00'))
        self.assertEqual(self.client.session['order_summary']['rooms_count'], 0)

    def test_foreign_variant_not_accepted_as_regular_extra(self):
        response = self._calc({
            'service_id': self.standard.id, 'rooms': 1, 'bathrooms': 1,
            'additional_services': [{'id': self.sofa.id, 'quantity': 1}],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.json()['total_price'])), Decimal('220.00'))
        self.assertEqual(response.json()['details']['additional_services_names'], [])

    def test_session_summary_flags_variant_service(self):
        self._calc({
            'service_id': self.service.id,
            'additional_services': [{'id': self.sofa.id, 'quantity': 1}],
        })
        summary = self.client.session['order_summary']
        self.assertTrue(summary['is_variant_based'])
        self.assertEqual(summary['additional_services_details'][0]['name'], 'Sofa 2-seater')
