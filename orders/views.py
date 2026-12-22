# ПУТЬ: orders/views.py

import logging
import stripe
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django_ratelimit.decorators import ratelimit
from core.attribution import apply_attribution
from core.ratelimit_keys import client_ip
from accounts.models import Profile
from core.utils import format_duration, safe_referer, send_gmail_message
from products.models import Service, AdditionalService
from .forms import OrderCreateForm
from .models import Order, City, ProcessedStripeEvent
from .scheduling import (
    SLOT_STEP_MINUTES,
    WORK_DAY_END,
    WORK_DAY_START,
    order_duration,
    resolve_duration,
    slot_is_booked,
)

# --- НАСТРОЙКА STRIPE ---
stripe.api_key = settings.STRIPE_SECRET_KEY

logger = logging.getLogger(__name__)

def _send_order_confirmation_email(order):
    """Отправляет подтверждение клиенту и уведомление администратору."""
    try:
        # Словари для человекочитаемых значений
        frequency_labels = {
            'one_time': 'Разовая уборка',
            'weekly': 'Раз в неделю',
            'bi_weekly': 'Раз в 2 недели',
            'monthly': 'Раз в месяц',
        }
        payment_labels = {
            'cash': 'Наличные',
            'card': 'Картой онлайн',
        }
        
        # Формируем полный адрес
        full_address = f"{order.street} {order.building_number}"
        if order.apartment_number:
            full_address += f", кв. {order.apartment_number}"
        full_address += f", {order.postal_code}"
        if order.city:
            full_address += f", {order.city.name}"
        
        # === ПИСЬМО КЛИЕНТУ ===
        if order.customer_email:
            subject_client = f"Ваш заказ №{order.id} на сайте Gold Clean принят"
            message_body_client = (
                f"Здравствуйте, {order.customer_name}!\n\n"
                f"Спасибо за ваш заказ! Мы получили вашу заявку №{order.id} и скоро свяжемся с вами для подтверждения всех деталей.\n"
                f"\n**Детали вашего заказа:**\n"
                f"  Услуга: {order.service.name}\n"
                f"  Итоговая стоимость: {order.total_price} zł\n"
                f"  Желаемая дата и время: {order.cleaning_date.strftime('%d.%m.%Y')} в {order.cleaning_time.strftime('%H:%M')}\n"
                f"  Адрес: {full_address}\n"
            )
            if order.additional_services_details:
                service_names = [service['name'] for service in order.additional_services_details]
                message_body_client += f"  Дополнительные услуги: {', '.join(service_names)}\n"
            message_body_client += f"\nС уважением,\nКоманда Gold Clean\n"
            send_gmail_message(subject_client, message_body_client, [order.customer_email])
        else:
            logger.warning(f"Не удалось отправить письмо клиенту для заказа {order.id}: email не указан.")
        
        # === ПИСЬМО АДМИНИСТРАТОРУ ===
        admin_email = getattr(settings, 'ADMIN_EMAIL', 'goldclean2026@gmail.com')
        subject_admin = f"🧹 Новый заказ №{order.id} на сайте Gold Clean!"
        
        # Полный адрес для админа с дополнительными деталями
        full_address_admin = f"{order.street} {order.building_number}"
        if order.apartment_number:
            full_address_admin += f", кв. {order.apartment_number}"
        full_address_admin += f", {order.postal_code}"
        if order.city:
            full_address_admin += f", {order.city.name}"
        if order.entrance:
            full_address_admin += f", подъезд {order.entrance}"
        if order.floor:
            full_address_admin += f", этаж {order.floor}"
        if order.intercom_code:
            full_address_admin += f", домофон {order.intercom_code}"
        
        message_body_admin = (
            f"═══════════════════════════════════════\n"
            f"   НОВЫЙ ЗАКАЗ №{order.id}\n"
            f"═══════════════════════════════════════\n\n"
            f"👤 ДАННЫЕ КЛИЕНТА:\n"
            f"   Имя: {order.customer_name}\n"
            f"   Телефон: {order.customer_phone}\n"
            f"   Email: {order.customer_email or 'Не указан'}\n"
            f"\n"
            f"🧹 ДЕТАЛИ ЗАКАЗА:\n"
            f"   Услуга: {order.service.name}\n"
            f"   Частота: {frequency_labels.get(order.frequency, order.frequency)}\n"
        )
        
        # Параметры помещения
        if order.rooms_count:
            message_body_admin += f"   Комнат: {order.rooms_count}\n"
        if order.bathrooms_count:
            message_body_admin += f"   Ванных комнат: {order.bathrooms_count}\n"
        if order.sqm:
            message_body_admin += f"   Площадь: {order.sqm} м²\n"
        if order.window_count:
            message_body_admin += f"   Окон: {order.window_count}\n"
        
        # Дополнительные опции
        if order.is_private_house:
            message_body_admin += f"   🏠 Частный дом: Да\n"
        if order.bring_vacuum_cleaner:
            message_body_admin += f"   🔌 Привезти пылесос: Да\n"
        if order.has_animals:
            message_body_admin += f"   🐾 Животные в доме: Да\n"
        
        # Дополнительные услуги
        if order.additional_services_details:
            service_names = [service['name'] for service in order.additional_services_details]
            message_body_admin += f"   Доп. услуги: {', '.join(service_names)}\n"
        
        message_body_admin += (
            f"\n"
            f"💰 СТОИМОСТЬ И ОПЛАТА:\n"
            f"   Итого: {order.total_price} zł\n"
        )
        if order.delivery_charge and order.delivery_charge > 0:
            message_body_admin += f"   Доставка: {order.delivery_charge} zł\n"
        message_body_admin += f"   Способ оплаты: {payment_labels.get(order.payment_method, order.payment_method)}\n"
        
        message_body_admin += (
            f"\n"
            f"📅 ДАТА И ВРЕМЯ:\n"
            f"   Дата: {order.cleaning_date.strftime('%d.%m.%Y')}\n"
            f"   Время: {order.cleaning_time.strftime('%H:%M')}\n"
        )
        if order.estimated_duration_minutes:
            message_body_admin += f"   Длительность: {format_duration(order.estimated_duration_minutes)}\n"
        
        message_body_admin += (
            f"\n"
            f"📍 АДРЕС:\n"
            f"   {full_address_admin}\n"
        )
        
        if order.comments:
            message_body_admin += (
                f"\n"
                f"💬 КОММЕНТАРИИ:\n"
                f"   {order.comments}\n"
            )
        
        message_body_admin += (
            f"\n"
            f"═══════════════════════════════════════\n"
            f"Пожалуйста, свяжитесь с клиентом для подтверждения заказа.\n"
        )
        
        send_gmail_message(subject_admin, message_body_admin, [admin_email])
        logger.info(f"Email уведомления для заказа {order.id} успешно отправлены.")
        
    except Exception as e:
        logger.error(f"Произошла ошибка при отправке email для заказа {order.id}: {e}", exc_info=True)
def _process_order_details_from_summary(order, summary):
    if summary.get('is_window_service'):
        order.window_count = summary.get('window_count', 0)
    else:
        order.rooms_count = summary.get('rooms_count', 0)
        order.bathrooms_count = summary.get('bathrooms_count', 0)
        sqm_value = summary.get('sqm', 0)
        order.sqm = Decimal(str(sqm_value)) if sqm_value else 0
        order.frequency = summary.get('frequency', 'one_time')
        order.bring_vacuum_cleaner = summary.get('bring_vacuum', False)
        order.is_private_house = summary.get('is_private_house', False)
        order.has_animals = summary.get('has_animals', False)
        order.estimated_duration_minutes = summary.get('estimated_duration_minutes', 0)


@ratelimit(key=client_ip, rate='10/m', method='POST', block=True)
def order_create(request: HttpRequest) -> HttpResponse:
    summary = request.session.get('order_summary')
    if not summary:
        # Пришли с карты на /emblem/: город запоминаем и ведём прямо к калькулятору
        city_name = request.GET.get('city')
        if city_name:
            request.session['map_city'] = str(city_name)[:100]
            messages.info(
                request,
                _("Town selected: %(city)s. Calculate your price.") % {'city': city_name},
            )
            return redirect(reverse('index') + '#calculator-section')
        messages.error(request, _("Your session has expired. Please calculate the cost again."))
        return redirect('index')
    try:
        summary_total_price = Decimal(str(summary.get('total_price', '0.00')))
        summary_service_id = summary.get('service_id')
        if not isinstance(summary_service_id, int): raise ValueError("Invalid service ID in session summary.")
    except Exception:
        messages.error(request, _("Invalid order summary data. Please calculate the cost again."))
        if 'order_summary' in request.session: del request.session['order_summary']
        return redirect('index')
    # Длительность новой брони для проверки занятости: оценка калькулятора →
    # базовая длительность услуги → дефолт (та же цепочка, что в available_slots).
    summary_service = Service.objects.filter(id=summary_service_id).first()
    booking_duration = resolve_duration(summary.get('estimated_duration_minutes'), summary_service)
    cities = City.objects.order_by('delivery_charge', 'name')
    user_profile = None
    if request.user.is_authenticated:
        user_profile, created = Profile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        form = OrderCreateForm(request.POST, booking_duration=booking_duration)
        if form.is_valid():
            order = form.save(commit=False)
            selected_city = form.cleaned_data['city']
            delivery_charge = selected_city.delivery_charge
            base_price = summary_total_price 
            final_price = base_price + delivery_charge
            if request.user.is_authenticated and user_profile and user_profile.penalty_balance > 0:
                penalty_balance_applied = user_profile.penalty_balance
                final_price += penalty_balance_applied
                penalty_note = _("\n[System Note] Added outstanding penalty of {fee} zł.").format(fee=penalty_balance_applied)
                order.comments = (form.cleaned_data.get('comments') or "") + penalty_note
                user_profile.penalty_balance = Decimal('0.00')
                user_profile.save()
            
            # Деактивированная услуга не оформляется даже из живой сессии
            order.service = get_object_or_404(Service, id=summary_service_id, is_active=True)
            order.total_price = final_price
            order.delivery_charge = delivery_charge
            if request.user.is_authenticated:
                # Привязка к аккаунту: без неё заказ не попадает в «Мои заказы»,
                # и клиент не может отменить его сам — штраф тогда не срабатывает.
                order.user = request.user
            _process_order_details_from_summary(order, summary)
            attribution_fields = apply_attribution(order, request)
            order.save()
            if attribution_fields:
                order.save(update_fields=attribution_fields)
            # Метка в сессии: success-страница и оплата читают только свой заказ
            request.session['last_order_id'] = order.id
            # Отключаем скидку нового клиента после первого заказа
            if request.user.is_authenticated:
                try:
                    profile = request.user.profile
                    if profile.is_new_client:
                        profile.use_new_client_discount()
                except Exception:
                    logger.exception('New-client discount flag failed for order %s', order.id)
            
            # --- ЛОГИКА SNAPSHOT ---
            details = summary.get('additional_services_details')
            if details and not summary.get('is_window_service'):
                order.additional_services_details = details
                order.save()
            # -----------------------

            if 'order_summary' in request.session:
                del request.session['order_summary']
            request.session.pop('map_city', None)
            
            # Telegram уведомление (после полного сохранения)
            try:
                from core.telegram import notify_new_order
                notify_new_order(order)
            except Exception:
                logger.exception('Telegram order notify failed for order %s', order.id)

            # Атрибуция: заказ по ссылке бота из Telegram отмечает своего лида
            try:
                from core.outreach import link_order_to_lead
                link_order_to_lead(order, request)
            except Exception:
                logger.exception('Lead attribution failed for order %s', order.id)
            
            if order.payment_method == 'cash':
                _send_order_confirmation_email(order)

            if order.payment_method == 'card':
                return redirect(reverse('orders:create_checkout_session', kwargs={'order_id': order.id}))
            else:
                return redirect('orders:order_success')
        else:
            # === ВАЛИДАЦИЯ НЕ ПРОШЛА ===
            messages.error(request, _("Please correct the errors below."))
            
            # Проходимся по всем ошибкам формы
            for field in form.errors:
                if field in form.fields:
                    # Получаем текущие классы виджета (например, 'form-control')
                    current_classes = form.fields[field].widget.attrs.get('class', '')
                    # Добавляем класс 'is-invalid', если его там еще нет
                    if 'is-invalid' not in current_classes:
                        form.fields[field].widget.attrs['class'] = f"{current_classes} is-invalid"
            
    else:
        initial_data = {}
        if request.user.is_authenticated and user_profile:
            initial_data = {'customer_name': request.user.get_full_name() or request.user.username, 'customer_email': request.user.email}
        # Город, выбранный на карте /emblem/: из ссылки или из сохранённой сессии
        map_city = request.GET.get('city') or request.session.get('map_city')
        if map_city:
            city = cities.filter(name__iexact=str(map_city)[:100]).first()
            if city:
                initial_data['city'] = city
        form = OrderCreateForm(initial=initial_data, booking_duration=booking_duration)
    
    penalty_balance = user_profile.penalty_balance if user_profile else Decimal('0.00')
    context = {'form': form, 'summary': summary, 'cities': cities, 'penalty_balance': penalty_balance}
    return render(request, 'orders/create_order.html', context)


@ratelimit(key=client_ip, rate='30/m', method='GET', block=False)
@require_GET
def available_slots(request: HttpRequest) -> JsonResponse:
    """Занятые 30-минутные слоты на дату для чипов времени на странице
    заказа. UI дизейблит чипы поверх ответа; crafted POST всё равно ловит
    форма — эндпоинт только прогрессивное улучшение."""
    if getattr(request, 'limited', False):
        return JsonResponse({'error': _('Too many requests. Please try again in a minute.')}, status=429)

    summary = request.session.get('order_summary')
    if not summary:
        # Как и order_create: расписание показываем только в живой сессии
        # калькулятора, иначе слоты дёргают посторонние запросы.
        return JsonResponse(
            {'error': _('Your session has expired. Please calculate the cost again.')}, status=400
        )
    raw_date = request.GET.get('date')
    try:
        target_date = date.fromisoformat(raw_date)
    except (TypeError, ValueError):
        return JsonResponse({'error': _('Invalid date.')}, status=400)
    if target_date < timezone.localdate():
        return JsonResponse({'error': _('Please choose today or a later date.')}, status=400)

    # Сервис может быть удалён из сессии — цепочка fallback-ов переживёт и это.
    service = Service.objects.filter(id=summary.get('service_id')).first()
    duration = resolve_duration(summary.get('estimated_duration_minutes'), service)
    # Активные заказы дня → интервалы [cleaning_time, +длительность)
    intervals = [
        (order.cleaning_time, order_duration(order))
        for order in (
            Order.objects
            .filter(cleaning_date=target_date)
            .exclude(status='canceled')
            .select_related('service')
        )
    ]

    now_local = timezone.localtime()
    disabled = []
    slot_dt = datetime.combine(target_date, WORK_DAY_START)
    end_dt = datetime.combine(target_date, WORK_DAY_END)
    while slot_dt <= end_dt:
        slot = slot_dt.time()
        overlaps = slot_is_booked(slot, duration, intervals)
        # На сегодня прошедшие слоты тоже закрыты — брони задним числом нет.
        already_past = target_date == now_local.date() and slot <= now_local.time()
        if overlaps or already_past:
            disabled.append(slot.strftime('%H:%M'))
        slot_dt += timedelta(minutes=SLOT_STEP_MINUTES)
    return JsonResponse({
        'date': target_date.isoformat(),
        'duration_minutes': duration,
        'disabled': disabled,
    })

def _consume_purchase_tracking(request: HttpRequest, order: Order | None) -> bool:
    """Событие purchase уходит один раз на заказ, даже если страницу успеха обновить."""
    if order is None or request.session.get('purchase_tracked_order_id') == order.pk:
        return False
    request.session['purchase_tracked_order_id'] = order.pk
    return True


def order_success(request: HttpRequest) -> HttpResponse:
    # Заказ берём только из сессии этого посетителя: раньше анонимам показывался чужой последний заказ
    order = Order.objects.filter(pk=request.session.get('last_order_id')).first()
    return render(request, 'orders/order_success.html', {
        'order': order,
        'track_purchase': _consume_purchase_tracking(request, order),
    })

def start_kitchen_order(request):
    if request.method == 'POST':
        try:
            KITCHEN_SERVICE_SLUG = 'kitchen-cleaning'
            kitchen_service = Service.objects.get(slug=KITCHEN_SERVICE_SLUG, is_active=True)
            total_price = kitchen_service.base_price
            additional_services_ids_str = request.POST.get('additional_services_ids', '')
            additional_services_ids = [int(sid) for sid in additional_services_ids_str.split(',')] if additional_services_ids_str else []
            
            additional_services_details = []
            if additional_services_ids:
                add_services_objs = AdditionalService.objects.filter(id__in=additional_services_ids)
                for svc in add_services_objs:
                    total_price += svc.price
                    additional_services_details.append({
                        'name': svc.name,
                        'price': float(svc.price),
                        'quantity': 1
                    })

            summary = {
                'service_id': kitchen_service.id, 'service_name': str(kitchen_service.name),
                'is_window_service': False, 'rooms_count': 0, 'bathrooms_count': 0, 'sqm': 0,
                'additional_services_details': additional_services_details,
                'frequency': 'one_time',
                'bring_vacuum': False, 'is_private_house': False,
                'estimated_duration_minutes': kitchen_service.base_duration_minutes,
                'total_price': str(total_price),
            }
            request.session['order_summary'] = summary
            return redirect(reverse('orders:order_create'))
        except Service.DoesNotExist:
            messages.error(request, _("Kitchen Cleaning service is not available at the moment."))
            return redirect('kitchen_cleaning')
        except Exception as e:
            logger.error(f"Error starting kitchen order: {e}", exc_info=True)
            messages.error(request, _("An unexpected error occurred. Please try again."))
            return redirect('kitchen_cleaning')
    return redirect('kitchen_cleaning')

def create_checkout_session(request: HttpRequest, order_id: int) -> HttpResponse:
    order = get_object_or_404(Order, pk=order_id)
    # Чужой заказ (или перебор id) оплачивать нельзя: разрешаем владельцу и своей сессии
    is_owner = request.user.is_authenticated and order.user_id == request.user.id
    is_session_order = request.session.get('last_order_id') == order.id
    if not (is_owner or is_session_order):
        raise Http404
    if order.payment_status == 'paid':
        messages.error(request, _("This order has already been paid for."))
        return redirect('index')
    success_url = request.build_absolute_uri(reverse('orders:payment_success'))
    cancel_url = request.build_absolute_uri(reverse('orders:payment_cancel'))
    try:
        session = stripe.checkout.Session.create(
            payment_method_types=['card', 'blik'],
            line_items=[{
                'price_data': {
                    'currency': 'pln',
                    'product_data': {'name': f'Order #{order.id} - {order.service.name}'},
                    'unit_amount': int(order.total_price * 100),
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=success_url,
            cancel_url=cancel_url,
            customer_email=order.customer_email,
            metadata={'order_id': order.id}
        )
        order.stripe_session_id = session.id
        order.save()
        return redirect(session.url)
    except Exception as e:
        logger.error(f"Stripe session creation failed for order {order.id}: {e}", exc_info=True)
        return HttpResponse(_("An error occurred while creating the payment session. Please try again later."), status=500)

class PaymentSuccessView(TemplateView):
    template_name = 'orders/payment_success.html'

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        order = Order.objects.filter(pk=self.request.session.get('last_order_id')).first()
        context['order'] = order
        context['track_purchase'] = _consume_purchase_tracking(self.request, order)
        return context

class PaymentCancelView(TemplateView):
    template_name = 'orders/payment_cancel.html'


def initialize_order(request):
    if request.method == 'POST':
        service_id = request.POST.get('service_id')
        if not service_id:
            messages.error(request, _("Please select a service."))
            return redirect(safe_referer(request))
        
        try:
            service = get_object_or_404(Service, id=service_id, is_active=True)
            if service.is_sqm_based or service.is_variant_based:
                # Без площади/вариантов цена не считается — ведём в калькулятор.
                return redirect(reverse('index') + f'?service={service.id}#calculator-section')
            summary = {
                'service_id': service.id,
                'service_name': str(service.name),
                'is_window_service': service.is_window_service,
                'is_kitchen_service': service.slug == 'kitchen-cleaning',
                'rooms_count': 1,
                'bathrooms_count': 1,
                'total_price': str(service.base_price),
                'additional_services_details': []
            }
            request.session['order_summary'] = summary
            return redirect(reverse('orders:order_create'))

        except Exception as e:
            logger.error(f"Error initializing order for service_id {service_id}: {e}")
            messages.error(request, _("An unexpected error occurred. Please try again."))
            return redirect('index')
            
    return redirect('index')    


def initialize_order_from_list(request):
    if request.method == 'POST':
        main_service_id = request.POST.get('main_service')
        additional_services_ids = request.POST.getlist('additional_services')

        if not main_service_id:
            messages.error(request, _("Please select a main service to proceed."))
            return redirect(safe_referer(request))

        try:
            main_service = get_object_or_404(Service, id=main_service_id, is_active=True)
            if main_service.is_sqm_based or main_service.is_variant_based:
                # Площадная услуга не считается без площади, вариант-услуга —
                # без выбранных позиций: обе требуют калькулятор.
                return redirect(reverse('index') + f'?service={main_service.id}#calculator-section')
            total_price = main_service.base_price

            additional_services_details = []
            if additional_services_ids:
                add_services_objs = AdditionalService.objects.filter(id__in=additional_services_ids)
                for svc in add_services_objs:
                    total_price += svc.price
                    additional_services_details.append({
                        'name': svc.name,
                        'price': float(svc.price),
                        'quantity': 1
                    })

            summary = {
                'service_id': main_service.id,
                'service_name': str(main_service.name),
                'is_window_service': main_service.is_window_service,
                'additional_services_details': additional_services_details,
                'rooms_count': 1,
                'bathrooms_count': 1,
                'sqm': 0,
                'frequency': 'one_time',
                'bring_vacuum': False,
                'is_private_house': False,
                'estimated_duration_minutes': main_service.base_duration_minutes,
                'total_price': str(total_price),
            }
            request.session['order_summary'] = summary
            return redirect(reverse('orders:order_create'))

        except Exception as e:
            logger.error(f"Error initializing order from list: {e}", exc_info=True)
            messages.error(request, _("An unexpected error occurred. Please try again."))
            return redirect('index')

    return redirect('index')
@csrf_exempt
def stripe_webhook(request: HttpRequest) -> HttpResponse:
    """Обработчик webhook от Stripe для подтверждения оплаты."""
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    webhook_secret = settings.STRIPE_WEBHOOK_SECRET

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
    except ValueError as e:
        logger.error(f"Stripe webhook: Invalid payload - {e}")
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Stripe webhook: Invalid signature - {e}")
        return HttpResponse(status=400)

    # Обработка успешной оплаты
    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        stripe_session_id = session.get('id')

        try:
            with transaction.atomic():
                # Дедупликация: повторная доставка события не должна менять заказ
                _, created = ProcessedStripeEvent.objects.get_or_create(event_id=event['id'])
                if not created:
                    logger.info(f"Stripe webhook: событие {event['id']} уже обработано")
                    return HttpResponse(status=200)
                order = Order.objects.get(stripe_session_id=stripe_session_id)
                # Сумма из Stripe обязана совпасть с заказом: иначе заказ мог
                # быть изменён между созданием сессии и оплатой. Событие
                # считаем обработанным (дедуп остаётся), но не помечаем
                # оплату — ручное разбирательство в логах.
                expected = int(order.total_price * 100)
                if session.get('amount_total') != expected:
                    logger.warning(
                        'Stripe webhook: amount mismatch, order %s: paid %s, expected %s',
                        order.id, session.get('amount_total'), expected,
                    )
                    return HttpResponse(status=200)
                order.payment_status = 'paid'
                order.save()
        except Order.DoesNotExist:
            logger.error(f"Stripe webhook: Заказ с session_id {stripe_session_id} не найден.")
            return HttpResponse(status=404)
        except Exception as e:
            logger.error(f"Stripe webhook: Ошибка обработки заказа - {e}", exc_info=True)
            return HttpResponse(status=500)

        # Письма — после фиксации транзакции: откат не оставит отправленных писем
        _send_order_confirmation_email(order)
        logger.info(f"Stripe webhook: Заказ {order.id} успешно оплачен, email отправлен.")

    return HttpResponse(status=200)
