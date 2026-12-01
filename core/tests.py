# ПУТЬ: core/tests.py
# КОНТЕКСТ: лимиты проверяем на LocMem-кэше, чтобы не зависеть от БД-таблицы
# и не мешать другим тестам, и с чистыми счётчиками в setUp.

import json

from django.core.cache import caches
from django.test import RequestFactory, TestCase, override_settings

from core.ratelimit_keys import client_ip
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
