# ПУТЬ: cleaning_service/orders/tests/test_integration.py
# КОНТЕКСТ: Проверка сквозного флоу "Калькулятор -> Сессия -> Заказ"

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.core import mail
from django.test import SimpleTestCase, TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.models import User
from products.models import Service, AdditionalService
from orders.forms import OrderCreateForm, OrderFullEditForm
from orders.models import Order, City, ProcessedStripeEvent
from orders.scheduling import DEFAULT_BOOKING_MINUTES, resolve_duration, slot_is_booked
from core.models import Lead

# Лимиты запросов проверяются отдельно (core.RateLimitTest, accounts):
# здесь важен сквозной флоу, а не 403 от накопленных POST соседних тестов.
@override_settings(RATELIMIT_ENABLE=False)
class OrderFlowIntegrationTest(TestCase):
    """
    Интеграционный тест проверяет полный цикл заказа:
    1. Расчет стоимости (API core).
    2. Сохранение данных в сессию.
    3. Оформление заказа (View orders).
    """

    def setUp(self):
        # 1. Настройка инфраструктуры данных
        self.client = Client()

        # Создаем город
        self.city = City.objects.create(name="Warsaw", delivery_charge=Decimal('10.00'))
        
        # Создаем основную услугу
        self.service = Service.objects.create(
            name="Standard Cleaning",
            slug="standard-cleaning",
            base_price=Decimal('100.00'),
            price_per_room=Decimal('20.00'),
            price_per_bathroom=Decimal('30.00'),
            base_duration_minutes=60,
            is_active=True
        )

        # Создаем доп. услугу
        self.add_service = AdditionalService.objects.create(
            name="Fridge Cleaning",
            price=Decimal('50.00'),
            duration_minutes=30,
            is_active=True
        )

    def test_full_order_creation_flow(self):
        """
        Сценарий: Пользователь выбирает 2 комнаты, 1 ванную и чистку холодильника.
        Ожидание: Цена рассчитана верно, заказ создан с правильной суммой.
        """
        
        # --- ШАГ 1: Эмуляция калькулятора (POST /calculate/) ---
        # Эмулируем AJAX запрос от JS
        calc_payload = {
            "service_id": self.service.id,
            "rooms": 2,      # +20 PLN (1 extra room)
            "bathrooms": 1,  # +0 PLN (base included)
            "frequency": "one_time",
            "additional_services": [{"id": self.add_service.id, "quantity": 1}] # +50 PLN
        }
        
        # Base (100) + Room (20) + Fridge (50) = 170.00 PLN
        expected_service_price = Decimal('170.00')

        response_calc = self.client.post(
            reverse('calculate_price'),
            data=calc_payload,
            content_type='application/json'
        )
        
        self.assertEqual(response_calc.status_code, 200)
        json_data = response_calc.json()
        self.assertEqual(float(json_data['total_price']), float(expected_service_price))

        # ПРОВЕРКА: Данные должны сохраниться в сессии
        session = self.client.session
        self.assertIn('order_summary', session)
        self.assertEqual(float(session['order_summary']['total_price']), float(expected_service_price))
        
        # --- ШАГ 2: Оформление заказа (POST /order/create/) ---
        order_payload = {
            'customer_name': 'Test User',
            'customer_phone': '123456789',
            'customer_email': 'test@example.com',
            'city': self.city.id, # Delivery +10.00
            'street': 'Test St',
            'postal_code': '00-001',
            'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '10:00',
            'payment_method': 'cash'
        }

        response_order = self.client.post(reverse('orders:order_create'), data=order_payload)

        # Ожидаем редирект на страницу успеха (т.к. оплата наличными)
        self.assertRedirects(response_order, reverse('orders:order_success'))

        # --- ШАГ 3: Проверка базы данных ---
        # Заказ должен быть создан
        self.assertEqual(Order.objects.count(), 1)
        created_order = Order.objects.first()

        # Проверка итоговой цены: Service (170) + Delivery (10) = 180
        expected_total = expected_service_price + self.city.delivery_charge
        self.assertEqual(created_order.total_price, expected_total)
        
        # Проверка JSON поля с доп. услугами
        self.assertEqual(len(created_order.additional_services_details), 1)
        self.assertEqual(created_order.additional_services_details[0]['name'], "Fridge Cleaning")

        # Проверка очистки сессии
        self.assertNotIn('order_summary', self.client.session)

        print(f"\n✅ TEST PASSED: Order created for {created_order.customer_name} with total {created_order.total_price} PLN")

    def test_variant_service_order_flow(self):
        """Химчистка: калькулятор вариантов → сессия → заказ со снапшотом позиций."""
        chem = Service.objects.create(
            name='Pranie chemiczne', slug='chem-order-test', base_price=Decimal('0.00'),
            price_per_room=Decimal('0.00'), price_per_bathroom=Decimal('0.00'),
            base_duration_minutes=30, is_variant_based=True, is_active=True,
        )
        sofa = AdditionalService.objects.create(
            name='Sofa 2-seater', parent_service=chem, price=Decimal('220.00'),
            is_quantity_based=True, duration_minutes=90, is_active=True,
        )
        carpet = AdditionalService.objects.create(
            name='Carpet', parent_service=chem, price=Decimal('16.00'),
            is_sqm_based=True, duration_minutes=60, is_active=True,
        )
        response_calc = self.client.post(
            reverse('calculate_price'),
            data={
                'service_id': chem.id,
                'additional_services': [
                    {'id': sofa.id, 'quantity': 2},
                    {'id': carpet.id, 'quantity': 1, 'sqm': 10},
                ],
            },
            content_type='application/json',
        )
        self.assertEqual(response_calc.status_code, 200)
        # 220×2 + 16×10 = 600
        self.assertEqual(Decimal(str(response_calc.json()['total_price'])), Decimal('600.00'))

        response_order = self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Test User',
            'customer_phone': '123456789',
            'customer_email': 'test@example.com',
            'city': self.city.id,
            'street': 'Test St',
            'postal_code': '00-001',
            'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '10:00',
            'payment_method': 'cash',
        })
        self.assertRedirects(response_order, reverse('orders:order_success'))
        order = Order.objects.get(service=chem)
        self.assertEqual(order.total_price, Decimal('600.00') + self.city.delivery_charge)
        names = [d['name'] for d in order.additional_services_details]
        self.assertIn('Sofa 2-seater (x2)', names)
        self.assertIn('Carpet (10 m²)', names)
        # Длительность: 30 + 90×2 + 60 = 270 — блокировка слотов считает её же.
        self.assertEqual(order.estimated_duration_minutes, 270)

        # 10:00 + 270 мин занято до 14:30: бронь на 12:00 отклоняется формой.
        self.client.post(
            reverse('calculate_price'),
            data={'service_id': chem.id, 'additional_services': [{'id': sofa.id, 'quantity': 2}, {'id': carpet.id, 'quantity': 1, 'sqm': 10}]},
            content_type='application/json',
        )
        conflict = self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Test User', 'customer_phone': '123456789',
            'customer_email': 'test@example.com', 'city': self.city.id,
            'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '12:00', 'payment_method': 'cash',
        })
        self.assertEqual(conflict.status_code, 200)
        self.assertEqual(Order.objects.filter(service=chem).count(), 1)

        # А 15:00 уже свободно — проходит.
        ok_slot = self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Test User', 'customer_phone': '123456789',
            'customer_email': 'test@example.com', 'city': self.city.id,
            'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '15:00', 'payment_method': 'cash',
        })
        self.assertRedirects(ok_slot, reverse('orders:order_success'))
        self.assertEqual(Order.objects.filter(service=chem).count(), 2)

    def test_window_service_order_flow_from_calculator(self):
        """Мытьё окон из калькулятора: створки → сессия → заказ с window_count."""
        window_service = Service.objects.create(
            name='Mycie okien', slug='windows-order-test', base_price=Decimal('45.00'),
            price_per_room=Decimal('0.00'), price_per_bathroom=Decimal('0.00'),
            price_per_sqm=Decimal('38.00'), is_window_service=True,
            base_duration_minutes=180, is_active=True,
        )
        resp = self.client.post(
            reverse('calculate_window_price'),
            data={'service_id': window_service.id, 'window_count': 7},
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Decimal(str(resp.json()['total_price'])), Decimal('266.00'))
        self.assertTrue(resp.json()['details']['is_window'])
        order_resp = self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Test User', 'customer_phone': '123456789',
            'customer_email': 'test@example.com', 'city': self.city.id,
            'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '10:00', 'payment_method': 'cash',
        })
        self.assertRedirects(order_resp, reverse('orders:order_success'))
        order = Order.objects.get(service=window_service)
        self.assertEqual(order.window_count, 7)
        self.assertEqual(order.total_price, Decimal('266.00') + self.city.delivery_charge)

    def test_animals_flag_reaches_order(self):
        """Модификатор «животные» доходит из калькулятора в заказ."""
        resp = self.client.post(
            reverse('calculate_price'),
            data={'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1, 'has_animals': True},
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        order_resp = self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Test User', 'customer_phone': '123456789',
            'customer_email': 'test@example.com', 'city': self.city.id,
            'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '10:00', 'payment_method': 'cash',
        })
        self.assertRedirects(order_resp, reverse('orders:order_success'))
        order = Order.objects.get(service=self.service)
        self.assertTrue(order.has_animals)

    def test_order_creation_captures_ad_attribution(self) -> None:
        self.client.get('/pl/?utm_source=google&utm_medium=cpc&utm_campaign=warsaw&gclid=gcl-123')
        calc_payload = {
            'service_id': self.service.id, 'rooms': 2, 'bathrooms': 1,
            'frequency': 'one_time', 'additional_services': [],
        }
        resp_calc = self.client.post(
            reverse('calculate_price'), data=calc_payload, content_type='application/json'
        )
        self.assertEqual(resp_calc.status_code, 200)
        order_payload = {
            'customer_name': 'Ad User',
            'customer_phone': '123456789',
            'customer_email': 'ad@example.com',
            'city': self.city.id,
            'street': 'Test St',
            'postal_code': '00-001',
            'building_number': '1',
            'cleaning_date': (date.today() + timedelta(days=7)).isoformat(),
            'cleaning_time': '10:00',
            'payment_method': 'cash',
        }
        response_order = self.client.post(reverse('orders:order_create'), data=order_payload)
        self.assertRedirects(response_order, reverse('orders:order_success'))
        order = Order.objects.order_by('-id').first()
        self.assertEqual(order.utm_source, 'google')
        self.assertEqual(order.utm_medium, 'cpc')
        self.assertEqual(order.utm_campaign, 'warsaw')
        self.assertEqual(order.gclid, 'gcl-123')
        self.assertEqual(order.utm_term, '')


def _make_order(**overrides) -> Order:
    """Заказ с минимальным набором полей для тестов доступа и webhook."""
    service = overrides.pop('service', None) or Service.objects.create(
        name='Std', slug='std-hook', base_price=Decimal('100.00'),
        price_per_room=Decimal('10.00'), price_per_bathroom=Decimal('10.00'),
        base_duration_minutes=60, is_active=True,
    )
    defaults = dict(
        service=service,
        customer_name='Jan', customer_phone='+48123123123',
        customer_email='client@example.com',
        street='Test', postal_code='00-001', building_number='1',
        cleaning_date=date(2025, 12, 1), cleaning_time=time(10, 0),
        total_price=Decimal('100.00'), payment_method='card',
        payment_status='pending', stripe_session_id='cs_test_1',
    )
    defaults.update(overrides)
    return Order.objects.create(**defaults)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class WebhookIdempotencyTest(TestCase):
    def test_duplicate_event_updates_order_and_sends_mail_once(self) -> None:
        order = _make_order()
        event = {
            'id': 'evt_1',
            'type': 'checkout.session.completed',
            'data': {'object': {'id': 'cs_test_1', 'amount_total': 10000}},
        }
        with patch('orders.views.stripe.Webhook.construct_event', return_value=event):
            first = self.client.post('/order/webhook/', data=b'{}', content_type='application/json')
            second = self.client.post('/order/webhook/', data=b'{}', content_type='application/json')

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.assertEqual(ProcessedStripeEvent.objects.count(), 1)
        # Клиенту + администратору, но только один раз
        self.assertEqual(len(mail.outbox), 2)


class OrderAccessTest(TestCase):
    def setUp(self) -> None:
        self.order = _make_order()

    def test_success_page_hides_foreign_order(self) -> None:
        response = self.client.get(reverse('orders:order_success'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(f"'{self.order.pk}'", response.content.decode())

    def test_success_page_shows_own_order(self) -> None:
        session = self.client.session
        session['last_order_id'] = self.order.id
        session.save()
        response = self.client.get(reverse('orders:order_success'))
        self.assertIn(f"'{self.order.pk}'", response.content.decode())

    def test_checkout_rejects_foreign_order(self) -> None:
        url = reverse('orders:create_checkout_session', args=[self.order.id])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_checkout_allows_session_order(self) -> None:
        session = self.client.session
        session['last_order_id'] = self.order.id
        session.save()
        fake_session = SimpleNamespace(id='cs_new', url='https://stripe.test/x')
        with patch('orders.views.stripe.checkout.Session.create', return_value=fake_session):
            url = reverse('orders:create_checkout_session', args=[self.order.id])
            response = self.client.get(url)
        self.assertEqual(response.status_code, 302)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class LeadAttributionTest(TestCase):
    """Заказ, оформленный из калькулятора по ссылке бота, отмечает карточку
    своего лида: статус «заказал», сумма заказа и заметка в рабочий чат."""

    def setUp(self):
        self.city = City.objects.create(name="Warsaw", delivery_charge=Decimal('10.00'))
        self.service = Service.objects.create(
            name="Standard Cleaning", slug="std-attr",
            base_price=Decimal('100.00'), price_per_room=Decimal('20.00'),
            price_per_bathroom=Decimal('30.00'), base_duration_minutes=60, is_active=True,
        )
        self.lead = Lead.objects.create(
            name='Anna', phone='+48123123123', email='anna@example.com',
        )

    def test_order_marks_lead_card_and_notifies(self) -> None:
        with patch('core.outreach.send_telegram') as notify:
            # лид в сессии — как после захода по ?lead=<токен> из бота
            session = self.client.session
            session['lead_id'] = self.lead.pk
            session.save()

            calc_payload = {
                'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1,
                'frequency': 'one_time',
            }
            response_calc = self.client.post(
                reverse('calculate_price'), data=calc_payload,
                content_type='application/json',
            )
            self.assertEqual(response_calc.status_code, 200)

            order_payload = {
                'customer_name': 'Test User', 'customer_phone': '123456789',
                'customer_email': 'test@example.com', 'city': self.city.id,
                'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
                'cleaning_date': (date.today() + timedelta(days=7)).isoformat(), 'cleaning_time': '10:00',
                'payment_method': 'cash',
            }
            response_order = self.client.post(reverse('orders:order_create'), data=order_payload)
            self.assertRedirects(response_order, reverse('orders:order_success'))

            # карточка лида получила статус и сумму (база 100 + доставка 10)
            self.lead.refresh_from_db()
            self.assertEqual(self.lead.order_status, 'ordered')
            self.assertEqual(self.lead.order_amount, Decimal('110.00'))
            notify.assert_called_once()
            self.assertIn('стал заказом', notify.call_args[0][0])

    def test_order_without_lead_session_leaves_card_untouched(self) -> None:
        with patch('core.outreach.send_telegram') as notify:
            calc_payload = {
                'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1,
                'frequency': 'one_time',
            }
            self.client.post(reverse('calculate_price'), data=calc_payload,
                             content_type='application/json')
            order_payload = {
                'customer_name': 'Test User', 'customer_phone': '123456789',
                'customer_email': 'test@example.com', 'city': self.city.id,
                'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
                'cleaning_date': (date.today() + timedelta(days=7)).isoformat(), 'cleaning_time': '10:00',
                'payment_method': 'cash',
            }
            self.client.post(reverse('orders:order_create'), data=order_payload)

            self.lead.refresh_from_db()
            self.assertEqual(self.lead.order_status, 'not_ordered')
            self.assertIsNone(self.lead.order_amount)
            notify.assert_not_called()


class MapCityPreselectTest(TestCase):
    """Карта на /emblem/: выбранный город доходит до формы заказа —
    через ссылку или через сессию, если посетитель ещё не считал цену."""

    def setUp(self):
        self.city = City.objects.create(name="Warsaw", delivery_charge=Decimal('10.00'))
        self.service = Service.objects.create(
            name="Standard Cleaning", slug="std-map",
            base_price=Decimal('100.00'), price_per_room=Decimal('20.00'),
            price_per_bathroom=Decimal('30.00'), base_duration_minutes=60, is_active=True,
        )

    def test_city_from_map_preselects_order_form(self) -> None:
        # без калькулятора город запоминается, а посетителя ведут прямо к калькулятору
        resp = self.client.get(reverse('orders:order_create'), {'city': 'warsaw'})
        self.assertRedirects(resp, reverse('index') + '#calculator-section')
        self.assertEqual(self.client.session['map_city'], 'warsaw')

        # после калькулятора форма открывается с уже выбранным городом
        self.client.post(
            reverse('calculate_price'),
            data={'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1,
                  'frequency': 'one_time'},
            content_type='application/json',
        )
        resp = self.client.get(reverse('orders:order_create'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'<option value="{self.city.id}" selected')


class CleaningScheduleValidationTest(TestCase):
    """UI (календарь minDate, чипы 08:00–20:00) — только сервис; сервер
    обязан отклонять crafted POST с прошлой датой и ночным временем."""

    def setUp(self) -> None:
        from datetime import timedelta
        from django.utils import timezone
        self.timezone = timezone
        self.city = City.objects.create(name='Warsaw', delivery_charge=Decimal('10.00'))
        self.yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        self.today = timezone.localdate().isoformat()

    def _form(self, cleaning_date: str, cleaning_time: str):
        from orders.forms import OrderCreateForm
        return OrderCreateForm(data={
            'customer_name': 'Anna Kowalska',
            'customer_phone': '+48 123 456 789',
            'customer_email': 'anna@example.com',
            'city': self.city.id,
            'street': 'Marszałkowska',
            'postal_code': '00-000',
            'building_number': '1',
            'cleaning_date': cleaning_date,
            'cleaning_time': cleaning_time,
            'payment_method': 'cash',
        })

    def test_past_date_rejected(self) -> None:
        form = self._form(self.yesterday, '09:00')
        self.assertFalse(form.is_valid())
        self.assertIn('cleaning_date', form.errors)

    def test_valid_today_accepted(self) -> None:
        self.assertTrue(self._form(self.today, '09:30').is_valid())

    def test_night_time_rejected(self) -> None:
        for bad in ('02:00', '20:30', '23:45'):
            with self.subTest(time=bad):
                form = self._form(self.today, bad)
                self.assertFalse(form.is_valid())
                self.assertIn('cleaning_time', form.errors)

    def test_odd_minutes_rejected(self) -> None:
        form = self._form(self.today, '09:15')
        self.assertFalse(form.is_valid())
        self.assertIn('cleaning_time', form.errors)

    def test_window_edges_accepted(self) -> None:
        for good in ('08:00', '20:00'):
            with self.subTest(time=good):
                self.assertTrue(self._form(self.today, good).is_valid())


class OrderAccountAndPaymentHardeningTest(TestCase):
    """Связка заказ↔аккаунт, штраф за отмену и оплата Stripe: заказ виден в
    «Мои заказы», оплаченный не редактируется, сумма webhook сверяется."""

    def setUp(self) -> None:
        from django.contrib.auth.models import User
        from django.core.cache import caches
        # несколько POST order_create за минуту — иначе лимит 10/m словит сам тест
        caches['ratelimit'].clear()
        self.user = User.objects.create_user('Penalty User', 'penalty@example.com', 'Szlachetny-Rydwan-9!')
        self.client.login(username='Penalty User', password='Szlachetny-Rydwan-9!')
        self.city = City.objects.create(name='Warsaw', delivery_charge=Decimal('10.00'))
        self.service = Service.objects.create(
            name='Std', slug='std-hardening', base_price=Decimal('100.00'),
            price_per_room=Decimal('20.00'), price_per_bathroom=Decimal('30.00'),
            base_duration_minutes=60, is_active=True,
        )

    def _create_order(self):
        from datetime import date, timedelta
        payload_date = (date.today() + timedelta(days=7)).isoformat()
        self.client.post(
            reverse('calculate_price'),
            data={'service_id': self.service.id, 'rooms': 1, 'bathrooms': 1, 'frequency': 'one_time'},
            content_type='application/json',
        )
        self.client.post(reverse('orders:order_create'), data={
            'customer_name': 'Penalty User', 'customer_phone': '123456789',
            'customer_email': 'penalty@example.com', 'city': self.city.id,
            'street': 'Test St', 'postal_code': '00-001', 'building_number': '1',
            'cleaning_date': payload_date, 'cleaning_time': '10:00',
            'payment_method': 'cash',
        })
        return Order.objects.filter(user=self.user).latest('id')

    def test_order_links_to_account_and_shows_in_my_orders(self) -> None:
        order = self._create_order()
        self.assertEqual(order.user_id, self.user.id)
        resp = self.client.get(reverse('order_list'))
        self.assertContains(resp, str(order.id))

    def test_paid_order_cannot_be_edited(self) -> None:
        from django.urls import reverse as _rev
        order = self._create_order()
        order.payment_status = 'paid'
        order.save()
        resp = self.client.get(_rev('order_edit', args=[order.id]))
        self.assertRedirects(resp, _rev('order_detail', args=[order.id]))
        resp_post = self.client.post(_rev('order_edit', args=[order.id]), data={})
        self.assertRedirects(resp_post, _rev('order_detail', args=[order.id]))
        order.refresh_from_db()
        self.assertEqual(order.service_id, self.service.id)

    def test_cancel_penalty_applied_once_and_consumed_by_next_order(self) -> None:
        from datetime import timedelta
        from django.utils import timezone
        from core.models import SiteConfiguration
        from accounts.models import Profile

        fee = Decimal(str(SiteConfiguration.get_solo().cancellation_fee))
        order = self._create_order()
        # уборка через 5 часов — внутри штрафного окна
        target = timezone.now() + timedelta(hours=5)
        order.cleaning_date = target.date()
        order.cleaning_time = target.time().replace(second=0, microsecond=0)
        order.save()

        self.client.post(reverse('cancel_order', args=[order.id]))
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(profile.penalty_balance, fee)
        order.refresh_from_db()
        self.assertEqual(order.status, 'canceled')

        # повторная отмена ничего не добавляет
        self.client.post(reverse('cancel_order', args=[order.id]))
        profile.refresh_from_db()
        self.assertEqual(profile.penalty_balance, fee)

        # следующий заказ поглощает штраф и обнуляет баланс
        second = self._create_order()
        expected = Decimal('100.00') + Decimal('10.00') + fee
        self.assertEqual(second.total_price, expected)
        profile.refresh_from_db()
        self.assertEqual(profile.penalty_balance, Decimal('0.00'))

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_test')
    def test_webhook_amount_mismatch_does_not_mark_paid(self) -> None:
        import json as _json
        import time as _time
        import hmac, hashlib

        order = self._create_order()
        order.stripe_session_id = 'cs_test_hardening'
        order.save()

        def signed_event(event_id: str, amount: int):
            payload = _json.dumps({
                'id': event_id, 'type': 'checkout.session.completed',
                'data': {'object': {'id': 'cs_test_hardening', 'amount_total': amount}},
            })
            t = str(int(_time.time()))
            sig = hmac.new(b'whsec_test', f'{t}.{payload}'.encode(), hashlib.sha256).hexdigest()
            return payload, f't={t},v1={sig}'

        # подделанная сумма — оплата не ставится
        payload, header = signed_event('evt_bad', int(order.total_price * 100) + 100)
        resp = self.client.post(reverse('orders:stripe_webhook'), data=payload,
                                content_type='application/json', HTTP_STRIPE_SIGNATURE=header)
        self.assertEqual(resp.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'pending')

        # честная сумма — оплата ставится
        payload, header = signed_event('evt_good', int(order.total_price * 100))
        resp = self.client.post(reverse('orders:stripe_webhook'), data=payload,
                                content_type='application/json', HTTP_STRIPE_SIGNATURE=header)
        self.assertEqual(resp.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')


class PurchaseTrackingTest(TestCase):
    """dataLayer purchase: точка-разделитель, один раз на заказ, карта тоже учтена."""

    def _login_last_order(self, order: Order) -> None:
        session = self.client.session
        session['last_order_id'] = order.pk
        session.save()

    def test_order_success_emits_unlocalized_purchase_once(self) -> None:
        order = _make_order(payment_method='cash', total_price=Decimal('680.50'))
        self._login_last_order(order)

        first = self.client.get(reverse('orders:order_success'))
        html = first.content.decode()
        self.assertIn("'event': 'purchase'", html)
        self.assertIn("'value': 680.50", html)
        self.assertNotIn('680,50', html)
        self.assertIn(f"'transaction_id': '{order.pk}'", html)
        self.assertIn("'currency': 'PLN'", html)
        self.assertIn("'item_name': 'Std'", html)

        second = self.client.get(reverse('orders:order_success'))
        self.assertEqual(second.status_code, 200)
        self.assertNotIn("'event': 'purchase'", second.content.decode())

    def test_payment_success_emits_purchase_for_card_order_once(self) -> None:
        order = _make_order(payment_method='card', total_price=Decimal('123.45'))
        self._login_last_order(order)

        first = self.client.get(reverse('orders:payment_success'))
        html = first.content.decode()
        self.assertEqual(first.status_code, 200)
        self.assertIn("'event': 'purchase'", html)
        self.assertIn("'value': 123.45", html)
        self.assertIn(f"'transaction_id': '{order.pk}'", html)
        self.assertIn("'items': [{", html)

        second = self.client.get(reverse('orders:payment_success'))
        self.assertNotIn("'event': 'purchase'", second.content.decode())

    def test_purchase_event_absent_without_session_order(self) -> None:
        html = self.client.get(reverse('orders:payment_success')).content.decode()
        self.assertNotIn("'event': 'purchase'", html)


# --- АВТОМАТИЧЕСКОЕ РАСПИСАНИЕ: занятые слоты без ручного подтверждения ---

class SchedulingMathTest(SimpleTestCase):
    """Полуоткрытые интервалы [start, start+d): стык — не конфликт."""

    def test_touching_endpoints_do_not_conflict(self) -> None:
        self.assertFalse(slot_is_booked(time(10, 0), 120, [(time(12, 0), 60)]))
        self.assertFalse(slot_is_booked(time(12, 0), 60, [(time(10, 0), 120)]))

    def test_overlap_detected_both_sides(self) -> None:
        intervals = [(time(10, 0), 150)]  # [10:00, 12:30)
        self.assertTrue(slot_is_booked(time(10, 30), 120, intervals))
        self.assertTrue(slot_is_booked(time(9, 30), 120, intervals))
        self.assertTrue(slot_is_booked(time(12, 0), 60, intervals))

    def test_duration_past_work_day_end_still_blocks(self) -> None:
        # конец чужой брони уходит за 20:00 — считаем минутами от полуночи
        self.assertTrue(slot_is_booked(time(19, 30), 60, [(time(20, 0), 60)]))
        self.assertFalse(slot_is_booked(time(18, 30), 60, [(time(20, 0), 60)]))

    def test_resolve_duration_fallback_chain(self) -> None:
        service = Service(base_duration_minutes=90)  # без save: БД не нужна
        self.assertEqual(resolve_duration(150, service), 150)
        self.assertEqual(resolve_duration(None, service), 90)
        self.assertEqual(resolve_duration(0, service), 90)  # 0 = «неизвестно»
        self.assertEqual(resolve_duration(None, None), DEFAULT_BOOKING_MINUTES)
        self.assertEqual(resolve_duration(0, None), DEFAULT_BOOKING_MINUTES)


class AvailableSlotsEndpointTest(TestCase):
    """GET /order/slots/?date=...: занятые слоты дня с учётом длительности
    брони из сессии; отменённые заказы и чужие даты не мешают."""

    def setUp(self) -> None:
        # несколько GET за минуту — лимит 30/m не должен словить сам тест
        from django.core.cache import caches
        caches['ratelimit'].clear()
        self.date = timezone.localdate() + timedelta(days=7)
        self.service = Service.objects.create(
            name='Std', slug='std-slots', base_price=Decimal('100.00'),
            price_per_room=Decimal('20.00'), price_per_bathroom=Decimal('30.00'),
            base_duration_minutes=60, is_active=True,
        )
        session = self.client.session
        session['order_summary'] = {
            'service_id': self.service.id, 'service_name': 'Std',
            'is_window_service': False, 'rooms_count': 1, 'bathrooms_count': 1,
            'sqm': 0, 'additional_services_details': [], 'frequency': 'one_time',
            'bring_vacuum': False, 'is_private_house': False,
            'estimated_duration_minutes': 120, 'total_price': '100.00',
        }
        session.save()

    def _slots(self, date_value: str | None = None):
        params = {'date': date_value} if date_value else {}
        return self.client.get(reverse('orders:available_slots'), params)

    def test_active_order_blocks_overlapping_slots_only(self) -> None:
        # активный заказ 10:00 на 150 минут → [10:00, 12:30); новая брони 120
        _make_order(service=self.service, cleaning_date=self.date,
                    cleaning_time=time(10, 0), estimated_duration_minutes=150)
        # заказ на другую дату не должен влиять
        _make_order(service=self.service, cleaning_date=self.date + timedelta(days=1),
                    cleaning_time=time(10, 0), estimated_duration_minutes=150)

        response = self._slots(self.date.isoformat())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['date'], self.date.isoformat())
        self.assertEqual(data['duration_minutes'], 120)
        # конфликт: слоты, чей [start, start+120) пересекает [600, 750) минут,
        # т.е. строго внутри (480, 750) → 08:30..12:00; стыки 08:00 и 12:30 свободны
        expected = ['08:30', '09:00', '09:30', '10:00', '10:30',
                    '11:00', '11:30', '12:00']
        self.assertEqual(data['disabled'], expected)
        self.assertNotIn('08:00', data['disabled'])
        self.assertNotIn('12:30', data['disabled'])

    def test_canceled_order_does_not_block(self) -> None:
        _make_order(service=self.service, cleaning_date=self.date,
                    cleaning_time=time(15, 0), estimated_duration_minutes=150,
                    status='canceled')
        data = self._slots(self.date.isoformat()).json()
        self.assertEqual(data['disabled'], [])

    def test_no_session_summary_returns_400(self) -> None:
        session = self.client.session
        del session['order_summary']
        session.save()
        response = self._slots()
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.json())

    def test_invalid_or_past_date_returns_400(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        for bad in (None, 'not-a-date', '2026-13-40', yesterday):
            with self.subTest(date=bad):
                response = self._slots(bad)
                self.assertEqual(response.status_code, 400)
                self.assertIn('error', response.json())

    def test_today_past_slots_disabled(self) -> None:
        # «сейчас» = 10:30 сегодня: слоты до 10:30 включительно недоступны
        fixed_now = timezone.make_aware(
            datetime.combine(timezone.localdate(), time(10, 30))
        )
        with patch('django.utils.timezone.localtime', return_value=fixed_now):
            data = self._slots(timezone.localdate().isoformat()).json()
        self.assertEqual(
            data['disabled'],
            ['08:00', '08:30', '09:00', '09:30', '10:00', '10:30'],
        )


class BookingConflictFormTest(TestCase):
    """Формы обязаны отвергать crafted POST поверх чужого активного заказа;
    редактирование своего заказа на его же время — валидно."""

    def setUp(self) -> None:
        self.city = City.objects.create(name='Warsaw', delivery_charge=Decimal('10.00'))
        self.service = Service.objects.create(
            name='Std', slug='std-conflict', base_price=Decimal('100.00'),
            price_per_room=Decimal('20.00'), price_per_bathroom=Decimal('30.00'),
            base_duration_minutes=60, is_active=True,
        )
        self.date = timezone.localdate() + timedelta(days=7)
        # активный заказ [10:00, 12:30) на эту дату
        self.existing = _make_order(
            service=self.service, cleaning_date=self.date,
            cleaning_time=time(10, 0), estimated_duration_minutes=150,
        )

    def _create_data(self, cleaning_time: str) -> dict:
        return {
            'customer_name': 'Anna Kowalska', 'customer_phone': '+48 123 456 789',
            'customer_email': 'anna@example.com', 'city': self.city.id,
            'street': 'Marszałkowska', 'postal_code': '00-000',
            'building_number': '1', 'cleaning_date': self.date.isoformat(),
            'cleaning_time': cleaning_time, 'payment_method': 'cash',
        }

    def _edit_form(self, order: Order, cleaning_time: str) -> OrderFullEditForm:
        return OrderFullEditForm(data={
            'service': self.service.id, 'rooms_count': 1, 'bathrooms_count': 1,
            'sqm': '50', 'cleaning_date': self.date.isoformat(),
            'cleaning_time': cleaning_time, 'comments': '',
        }, instance=order)

    def test_create_form_rejects_overlap(self) -> None:
        # [10:30, 12:30) пересекает [10:00, 12:30)
        form = OrderCreateForm(data=self._create_data('10:30'), booking_duration=120)
        self.assertFalse(form.is_valid())
        self.assertIn('cleaning_time', form.errors)

    def test_create_form_accepts_free_and_touching_slots(self) -> None:
        # [08:00, 10:00) и [12:30, 14:30) — стыки, не конфликт; 15:00 свободно
        for good in ('08:00', '12:30', '15:00'):
            with self.subTest(time=good):
                form = OrderCreateForm(data=self._create_data(good), booking_duration=120)
                self.assertTrue(form.is_valid())

    def test_create_form_without_duration_uses_default(self) -> None:
        # старые вызовы без kwarg-а: дефолт 60 минут; 10:00 всё ещё занят
        form = OrderCreateForm(data=self._create_data('10:00'))
        self.assertFalse(form.is_valid())
        self.assertIn('cleaning_time', form.errors)
        # 13:00 + 60 — свободно даже с дефолтом
        self.assertTrue(OrderCreateForm(data=self._create_data('13:00')).is_valid())

    def test_edit_form_allows_own_current_slot(self) -> None:
        # Своё время не конфликтует само с собой: existing [10:00, 12:30)
        # редактируется на его же 10:00 — свой pk исключается из конфликтов.
        # Реальное пересечение с чужим заказом проверяет тест ниже.
        self.assertTrue(self._edit_form(self.existing, '10:00').is_valid())

    def test_edit_form_rejects_move_onto_other_order(self) -> None:
        own = _make_order(service=self.service, cleaning_date=self.date,
                          cleaning_time=time(15, 0), estimated_duration_minutes=60)
        # перенос на 10:30 → [10:30, 11:30) пересекает [10:00, 12:30)
        form = self._edit_form(own, '10:30')
        self.assertFalse(form.is_valid())
        self.assertIn('cleaning_time', form.errors)
