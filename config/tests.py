# ПУТЬ: config/tests.py
# КОНТЕКСТ: блок SECURE_* включается только при DEBUG=False, а тесты идут с DEBUG=True,
# поэтому проверяем поведение middleware через override_settings, а не значения модуля.

from django.conf import settings
from django.test import TestCase, override_settings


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
