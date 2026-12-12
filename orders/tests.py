# ПУТЬ: cleaning_service/orders/tests/test_integration.py
# КОНТЕКСТ: Проверка сквозного флоу "Калькулятор -> Сессия -> Заказ"

from datetime import date, time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from products.models import Service, AdditionalService
from orders.models import Order, City, ProcessedStripeEvent
from core.models import Lead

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
            'cleaning_date': '2025-12-01',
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
            'data': {'object': {'id': 'cs_test_1'}},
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
                'cleaning_date': '2025-12-01', 'cleaning_time': '10:00',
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
                'cleaning_date': '2025-12-01', 'cleaning_time': '10:00',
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