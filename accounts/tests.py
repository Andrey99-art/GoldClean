# ПУТЬ: accounts/tests.py
# КОНТЕКСТ: сценарии кнопок «Create an account»/«Log in»: настоящие имена
# в username, уникальный email, вход по имени или email, безопасный next,
# редиректы для залогиненных и лимиты запросов.

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import caches
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings

from .validators import RealNameValidator

REG_URL = '/pl/accounts/register/'
LOGIN_URL = '/pl/accounts/login/'
STRONG_PW = 'Szlachetny-Rydwan-9!'

AUTH_TEST_SETTINGS = dict(
    RATELIMIT_ENABLE=True,
    CACHES={
        'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
        'ratelimit': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
    },
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)


@override_settings(**AUTH_TEST_SETTINGS)
class RegistrationFlowTest(TestCase):
    def setUp(self) -> None:
        caches['ratelimit'].clear()
        self.ips = 0

    def _register(
        self,
        username: str = 'Anna Kowalska',
        email: str = 'anna@example.com',
        password: str = STRONG_PW,
        extra: dict | None = None,
        client: Client | None = None,
        xff: str | None = None,
    ):
        # Свежий анонимный клиент по умолчанию: после регистрации происходит
        # авто-логин, и тот же клиент второй раз не зарегистрирует никого.
        self.ips += 1
        data = {
            'username': username,
            'email': email,
            'password1': password,
            'password2': password,
        }
        if extra:
            data.update(extra)
        cl = client or Client(raise_request_exception=False)
        response = cl.post(
            REG_URL, data,
            HTTP_HOST='localhost',
            HTTP_X_FORWARDED_FOR=xff or f'198.51.100.{self.ips}',
        )
        self.last_client = cl
        return response

    def test_register_real_name_auto_login(self) -> None:
        response = self._register('Anna Kowalska-Nowak', 'anna@example.com')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/pl/')
        user = User.objects.get(username='Anna Kowalska-Nowak')
        self.assertEqual(user.email, 'anna@example.com')
        self.assertTrue(user.check_password(STRONG_PW))
        self.assertTrue(hasattr(user, 'profile'))
        # авто-логин: сессия клиента, отправлявшего форму, ведёт на нового юзера
        self.assertEqual(int(self.last_client.session['_auth_user_id']), user.pk)

    def test_register_username_spacing_normalized(self) -> None:
        response = self._register('  Jan    Kowalski ', 'jan@example.com')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='Jan Kowalski').exists())

    def test_register_rejects_digits_and_symbols(self) -> None:
        for name in ('Anna2026', 'anna_kowalska', 'Jan!'):
            with self.subTest(name=name):
                response = self._register(name, f'{name}@example.com')
                self.assertEqual(response.status_code, 200)
                self.assertFalse(User.objects.filter(username=name).exists())
        body = response.content.decode('utf-8', 'replace')
        # локализованная подсказка/ошибка на /pl/
        self.assertIn('łączniki', body)

    def test_register_name_unique_case_insensitive(self) -> None:
        self._register('Anna Kowalska', 'anna@example.com')
        response = self._register('ANNA KOWALSKA', 'other@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)
        body = response.content.decode('utf-8', 'replace')
        self.assertIn('Ta nazwa jest już zajęta.', body)

    def test_register_email_unique(self) -> None:
        self._register('Anna Kowalska', 'anna@example.com')
        response = self._register('Jan Nowak', 'ANNA@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact='anna@example.com').count(), 1)
        body = response.content.decode('utf-8', 'replace')
        self.assertIn('Ten e-mail jest już zarejestrowany.', body)

    def test_register_weak_passwords_rejected(self) -> None:
        cases = [
            ('short name', 'Abc123'),
            ('common password', 'password123'),
            ('numeric password', '1234567890'),
        ]
        for username, pw in cases:
            with self.subTest(pw=pw):
                response = self._register(username.title(), f'{username.replace(" ", "")}@example.com', password=pw)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(User.objects.filter(username=username.title()).exists())

    def test_register_next_redirect_and_open_redirect_blocked(self) -> None:
        response = self._register('Jan Testowy', 'jan@example.com', extra={'next': '/pl/pricing/'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/pl/pricing/')

        evil = self._register('Ewa Testowa', 'ewa@example.com', extra={'next': 'https://evil.example/path'})
        self.assertEqual(evil.status_code, 302)
        self.assertEqual(evil['Location'], '/pl/')

        page = Client().get(REG_URL + '?next=/pl/pricing/', HTTP_HOST='localhost')
        self.assertIn('name="next" value="/pl/pricing/"', page.content.decode('utf-8', 'replace'))

    def test_logged_in_user_cannot_register(self) -> None:
        User.objects.create_user('Jan Kowalski', 'jan@example.com', STRONG_PW)
        self.client.login(username='Jan Kowalski', password=STRONG_PW)

        response = self.client.get(REG_URL, HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/pl/')

        second = self._register('Ewa Testowa', 'ewa@example.com', client=self.client)
        self.assertEqual(second.status_code, 302)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(int(self.client.session['_auth_user_id']),
                         User.objects.get(username='Jan Kowalski').pk)

    def test_register_page_has_generator_and_noindex(self) -> None:
        response = self.client.get(REG_URL, HTTP_HOST='localhost')
        body = response.content.decode('utf-8', 'replace')
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="pw-generate"', body)
        self.assertIn('id="pw-generated"', body)
        self.assertEqual(body.count('autocomplete="new-password"'), 2)
        self.assertIn('content="noindex, nofollow"', body)
        self.assertIn('autocomplete="username"', body)
        self.assertIn('autocomplete="email"', body)

    def test_register_rate_limit(self) -> None:
        codes = [
            self._register(name, f'rate{i}@example.com', xff='203.0.113.50').status_code
            for i, name in enumerate(('Rate First', 'Rate Second', 'Rate Third', 'Rate Fourth'))
        ]
        self.assertEqual(codes, [302, 302, 302, 403])


@override_settings(**AUTH_TEST_SETTINGS)
class LoginFlowTest(TestCase):
    def setUp(self) -> None:
        caches['ratelimit'].clear()
        self.user = User.objects.create_user('Jan Kowalski', 'jan@example.com', STRONG_PW)
        self.client = Client(raise_request_exception=False)

    def _login(self, username: str, password: str = STRONG_PW, extra: dict | None = None, client: Client | None = None):
        data = {'username': username, 'password': password}
        if extra:
            data.update(extra)
        return (client or self.client).post(LOGIN_URL, data, HTTP_HOST='localhost')

    def test_login_by_username(self) -> None:
        response = self._login('Jan Kowalski')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_by_email_any_case(self) -> None:
        for identifier in ('jan@example.com', 'JAN@EXAMPLE.COM'):
            with self.subTest(identifier=identifier):
                cl = Client(raise_request_exception=False)
                response = self._login(identifier, client=cl)
                self.assertEqual(response.status_code, 302, identifier)
                self.assertEqual(int(cl.session['_auth_user_id']), self.user.pk)

    def test_wrong_credentials_do_not_authenticate(self) -> None:
        for username, password in (('Jan Kowalski', 'Wrong-Password-9!'), ('Ghost User', STRONG_PW)):
            with self.subTest(username=username):
                cl = Client(raise_request_exception=False)
                response = self._login(username, password=password, client=cl)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn('_auth_user_id', cl.session)
                self.assertIn('alert-danger', response.content.decode('utf-8', 'replace'))

    def test_login_next_redirect_and_open_redirect_blocked(self) -> None:
        ok = self._login('Jan Kowalski', extra={'next': '/pl/pricing/'})
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(ok['Location'], '/pl/pricing/')

        cl = Client(raise_request_exception=False)
        evil = self._login('Jan Kowalski', extra={'next': 'https://evil.example/x'}, client=cl)
        self.assertEqual(evil.status_code, 302)
        self.assertIn(evil['Location'], ('/', '/pl/'))

        page = Client().get(LOGIN_URL + '?next=/pl/pricing/', HTTP_HOST='localhost')
        self.assertIn('name="next" value="/pl/pricing/"', page.content.decode('utf-8', 'replace'))

    def test_logged_in_user_is_redirected_from_login(self) -> None:
        self.client.login(username='Jan Kowalski', password=STRONG_PW)
        response = self.client.get(LOGIN_URL, HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 302)
        self.assertIn(response['Location'], ('/', '/pl/'))

    def test_login_page_autocomplete_and_noindex(self) -> None:
        response = self.client.get(LOGIN_URL, HTTP_HOST='localhost')
        body = response.content.decode('utf-8', 'replace')
        self.assertEqual(response.status_code, 200)
        self.assertIn('autocomplete="username"', body)
        self.assertIn('autocomplete="current-password"', body)
        self.assertIn('content="noindex, nofollow"', body)

    def test_login_rate_limit(self) -> None:
        # Окно лимита привязано к реальной минуте: без заморозки часов серия
        # из шести POST может попасть на границу минуты и счётчик обнулится.
        with patch('time.time', return_value=1_800_000_000.0):
            codes = [
                self._login('Jan Kowalski', password='Wrong-Password-9!').status_code
                for _ in range(6)
            ]
        self.assertEqual(codes, [200, 200, 200, 200, 200, 403])

    def test_logout_clears_session(self) -> None:
        self.client.login(username='Jan Kowalski', password=STRONG_PW)
        response = self.client.post('/pl/accounts/logout/', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)


class RealNameValidatorTest(TestCase):
    def test_accepts_real_names(self) -> None:
        validator = RealNameValidator()
        for value in ('Anna Kowalska-Nowak', "Zoë d'Haene", 'Анна Иванова', "O’Connor"):
            with self.subTest(value=value):
                validator(value)

    def test_rejects_digits_symbols_and_empty(self) -> None:
        validator = RealNameValidator()
        for value in ('Anna2026', 'user_name', 'Jan!', '   '):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    validator(value)
