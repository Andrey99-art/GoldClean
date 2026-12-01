# ПУТЬ: config/tests.py
# КОНТЕКСТ: блок SECURE_* включается только при DEBUG=False, а тесты идут с DEBUG=True,
# поэтому проверяем поведение middleware через override_settings, а не значения модуля.

from django.conf import settings
from django.test import TestCase, override_settings

from datetime import date, time
from decimal import Decimal

from django.contrib.auth.models import User
from orders.models import Order
from products.models import Service


class SecuritySettingsTest(TestCase):
    def test_proxy_header_configured(self):
        self.assertEqual(
            settings.SECURE_PROXY_SSL_HEADER,
            ('HTTP_X_FORWARDED_PROTO', 'https'),
        )

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_https_redirect_when_enabled(self):
        response = self.client.get('/pl/')
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response['Location'].startswith('https://'))

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_no_redirect_when_disabled(self):
        self.assertEqual(self.client.get('/pl/').status_code, 200)

    @override_settings(CSRF_COOKIE_SECURE=True, SESSION_COOKIE_SECURE=True, SECURE_SSL_REDIRECT=False)
    def test_secure_cookies_when_enabled(self):
        response = self.client.get('/pl/')
        csrf_cookie = response.cookies.get('csrftoken')
        self.assertIsNotNone(csrf_cookie)
        self.assertTrue(csrf_cookie['secure'])


def _make_order(service: Service, status: str, total: Decimal) -> Order:
    return Order.objects.create(
        service=service,
        customer_name='Jan',
        customer_phone='+48123123123',
        customer_email='j@example.com',
        street='Test',
        postal_code='00-001',
        building_number='1',
        cleaning_date=date(2025, 12, 1),
        cleaning_time=time(10, 0),
        total_price=total,
        status=status,
    )


class AdminDashboardTest(TestCase):
    def setUp(self) -> None:
        user = User.objects.create_superuser('admin', 'a@example.com', 'pass12345')
        self.client.force_login(user)
        self.service = Service.objects.create(
            name='Std', slug='std-admin', base_price=Decimal('100.00'),
            price_per_room=Decimal('0'), price_per_bathroom=Decimal('0'),
            base_duration_minutes=60, is_active=True,
        )

    def test_stats_count_real_statuses(self) -> None:
        _make_order(self.service, 'new', Decimal('100.00'))
        _make_order(self.service, 'new', Decimal('50.00'))
        _make_order(self.service, 'completed', Decimal('200.00'))

        response = self.client.get('/admin/')

        self.assertEqual(response.status_code, 200)
        stats = response.context['stats']
        self.assertEqual(stats['pending_orders'], 2)
        self.assertEqual(stats['revenue_month'], '200')
