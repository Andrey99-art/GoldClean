# File: core/views.py

import hmac
import json
import logging
import re
from collections.abc import Iterable
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime, timedelta
from typing import Any

from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.core.mail import send_mail
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import EmailValidator
from django.utils import translation
from django.utils.html import escape
from django_ratelimit.decorators import ratelimit

from core.ratelimit_keys import client_ip
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.translation import gettext as _
from django.conf import settings
from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.templatetags.static import static
from django.urls import reverse
from django.db.models import Sum
from django.utils.translation import gettext_lazy as _

from gallery.models import GalleryImage
from accounts.models import Profile
from orders.models import Order, City
from products.models import AdditionalService, KitchenCleaningFeature, Service
from reviews.models import Review

from .attribution import attribution_for_request
from .models import CleaningArea
from .outreach import build_telegram_url, send_lead_optin_email
from .structured_data import localbusiness_jsonld
from .telegram_bot import get_lead_by_token, handle_update
from .utils import format_duration, safe_referer

logger = logging.getLogger(__name__)

# Constants
# Дефолтные значения (переопределяются из SiteConfiguration)
DISCOUNT_WEEKLY = Decimal('0.20')
DISCOUNT_BI_WEEKLY = Decimal('0.15')
DISCOUNT_MONTHLY = Decimal('0.10')
ADDITIONAL_ROOM_DURATION_MINUTES = 30
ADDITIONAL_BATHROOM_DURATION_MINUTES = 60
PRIVATE_HOUSE_MULTIPLIER = Decimal('1.2')

# Границы ввода: защита от отрицательных значений (давали отрицательную цену)
# и от переполнения при парсинге произвольных чисел из JSON.
# SQM совпадает со степпером на сайте: 10..500 м².
MIN_SQM = 10
MAX_SQM = 500
# Ковёр бывает и маленьким (прикроватный коврик), поэтому у варианта за м²
# нижняя граница 1, а не 10 как у площадных уборок.
MIN_VARIANT_SQM = 1
MAX_ROOMS = 50
MAX_BATHROOMS = 50
MAX_WINDOWS = 500
MAX_ADDITIONAL_QUANTITY = 20
VALID_FREQUENCIES = ('one_time', 'weekly', 'bi_weekly', 'monthly')

# Координаты городов для 3D-карты (модель City не хранит координаты).
# Города, добавленные в админке без записи здесь, остаются в поиске и карточке.
CITY_COORDS = {
    'Warszawa': (21.01, 52.23), 'Piastów': (20.71, 52.19), 'Pruszków': (20.81, 52.17),
    'Piaseczno': (21.02, 52.08), 'Sulejówek': (21.27, 52.25), 'Kobyłka': (21.20, 52.34),
    'Ożarów Mazowiecki': (20.80, 52.21), 'Zielonka': (21.13, 52.30), 'Legionowo': (20.93, 52.40),
    'Józefosław': (21.04, 52.13), 'Ząbki': (21.11, 52.31), 'Stare Babice': (20.79, 52.26),
    'Brwinów': (20.72, 52.14), 'Grodzisk Mazowiecki': (20.63, 52.10), 'Marki': (21.11, 52.33),
    'Raszyn': (20.90, 52.13), 'Łomianki': (20.89, 52.33), 'Łazy': (21.00, 52.02),
    'Nowa Iwiczna': (21.03, 52.12), 'Wołomin': (21.24, 52.34), 'Konstancin-Jeziorna': (21.12, 52.08),
    'Jabłonna': (20.91, 52.41), 'Młochów': (20.85, 52.11), 'Milanówek': (20.70, 52.12),
    'Mysiadło': (21.05, 52.03), 'Nowa Wola': (21.00, 52.09), 'Janki': (20.93, 52.10),
    'Góraszka': (21.31, 52.19),
}

@require_POST
@csrf_exempt
@ratelimit(key=client_ip, rate='30/m', method='POST', block=True)
def csp_report(request: HttpRequest) -> HttpResponse:
    """Приём CSP-отчётов: браузер шлёт их без CSRF-токена."""
    try:
        payload = json.loads(request.body or b'{}')
        report = payload.get('csp-report', payload)
        logger.warning('CSP violation: %s', json.dumps(report, ensure_ascii=False)[:2000])
    except (json.JSONDecodeError, AttributeError):
        logger.warning('CSP report: invalid payload')
    return HttpResponse(status=204)


@require_POST
@csrf_exempt
def telegram_webhook(request: HttpRequest) -> HttpResponse:
    """Webhook Bot API. Secret-токен в заголовке — единственный вход;
    сверяем до любой обработки. На разобранный update отвечаем 200 всегда:
    не-200 Telegram считает ошибкой и повторяет до бесконечности."""
    secret = getattr(settings, 'TELEGRAM_WEBHOOK_SECRET', '')
    if not secret:
        # незакрытый webhook принимать нельзя: любой знающий URL получит бота
        logger.error('TELEGRAM_WEBHOOK_SECRET не задан: webhook отключён')
        return HttpResponse(status=503)
    if not hmac.compare_digest(request.headers.get('X-Telegram-Bot-Api-Secret-Token', ''), secret):
        logger.warning('Telegram webhook: неверный secret-token')
        return HttpResponseForbidden()
    try:
        update = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        logger.warning('Telegram webhook: битый JSON')
        return HttpResponse(status=200)
    try:
        handle_update(update)
    except Exception:
        # сбой обработки не должен превращаться в ретраи Telegram
        logger.exception('Telegram webhook dispatch failed')
    return HttpResponse(status=200)


@require_POST
@csrf_protect
@ratelimit(key=client_ip, rate='3/m', method='POST', block=False)
def submit_lead_form(request: HttpRequest) -> HttpResponse:
    """
    Обработка pop-up формы захвата лидов.
    Отправляет данные на email администратора.
    """
    if getattr(request, 'limited', False):
        return JsonResponse({
            'success': False,
            'error': _('Too many requests. Please try again in a minute.'),
        }, status=429)

    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            return JsonResponse({
                'success': False,
                'error': _('Invalid data format.')
            }, status=400)

        values: dict[str, str] = {}
        for field in ('phone', 'name', 'email', 'message'):
            raw = data.get(field, '')
            if raw is None:
                raw = ''
            if not isinstance(raw, str):
                return JsonResponse({
                    'success': False,
                    'error': _('Invalid data.')
                }, status=400)
            values[field] = raw.strip()
        phone, name, email, message = (
            values['phone'], values['name'], values['email'], values['message'],
        )

        # Валидация: лимиты совпадают с max_length полей модели Lead
        if not phone or not name or not email:
            return JsonResponse({
                'success': False,
                'error': _('Please fill in all required fields.')
            }, status=400)

        if len(name) > 100 or len(phone) > 20 or len(email) > 254 or len(message) > 2000:
            return JsonResponse({
                'success': False,
                'error': _('Invalid data.')
            }, status=400)

        # Телефон: цифры/пробелы/скобки/дефис, минимум 6 цифр; переводы строк
        # в имени/почте/телефоне ломают заголовок письма.
        if (
            not re.fullmatch(r'\+?[0-9 ()\-]{6,20}', phone)
            or sum(ch.isdigit() for ch in phone) < 6
            or any(ord(ch) < 32 for ch in name + email + phone)
        ):
            return JsonResponse({
                'success': False,
                'error': _('Invalid data.')
            }, status=400)

        try:
            EmailValidator()(email)
        except DjangoValidationError:
            return JsonResponse({
                'success': False,
                'error': _('Please provide a valid email address.')
            }, status=400)

        # Экранированные копии только для HTML-письма, в БД и текст пишем как есть
        safe_phone = escape(phone)
        safe_name = escape(name)
        safe_email = escape(email)
        safe_message = escape(message) if message else '<em style="color: #999;">Не указано</em>'
        
        # Формируем email
        subject = f'🔔 Новая заявка с сайта Gold Clean - {name}'
        
        # Текстовая версия
        text_content = f"""
Новая заявка с сайта Gold Clean!

📞 Телефон: {phone}
👤 Имя: {name}
📧 Email: {email}

💬 Сообщение:
{message if message else 'Не указано'}

---
Эта заявка отправлена через pop-up форму на сайте.
        """
        
        # HTML версия
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; background: #f9f9f9;">
            <div style="background: linear-gradient(135deg, #1a1a1a 0%, #2d2d2d 100%); padding: 20px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: #B89E40; margin: 0; font-size: 24px;">🔔 Новая заявка</h1>
                <p style="color: #fff; margin: 10px 0 0; opacity: 0.8;">Gold Clean Website</p>
            </div>
            
            <div style="background: #fff; padding: 25px; border: 1px solid #e0e0e0; border-top: none;">
                <table style="width: 100%; border-collapse: collapse;">
                    <tr>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0;">
                            <strong style="color: #666;">📞 Телефон:</strong>
                        </td>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0; text-align: right;">
                            <a href="tel:{safe_phone}" style="color: #B89E40; text-decoration: none; font-weight: bold;">{safe_phone}</a>
                        </td>
                    </tr>
                    <tr>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0;">
                            <strong style="color: #666;">👤 Имя:</strong>
                        </td>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0; text-align: right;">
                            {safe_name}
                        </td>
                    </tr>
                    <tr>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0;">
                            <strong style="color: #666;">📧 Email:</strong>
                        </td>
                        <td style="padding: 12px 0; border-bottom: 1px solid #f0f0f0; text-align: right;">
                            <a href="mailto:{safe_email}" style="color: #B89E40; text-decoration: none;">{safe_email}</a>
                        </td>
                    </tr>
                </table>

                <div style="margin-top: 20px; padding: 15px; background: #f8f8f8; border-radius: 8px;">
                    <strong style="color: #666;">💬 Сообщение:</strong>
                    <p style="margin: 10px 0 0; color: #333; line-height: 1.6;">
                        {safe_message}
                    </p>
                </div>
                

            </div>
            
            <div style="background: #1a1a1a; padding: 15px; border-radius: 0 0 10px 10px; text-align: center;">
                <p style="color: #888; margin: 0; font-size: 12px;">
                    Заявка отправлена через pop-up форму на сайте goldclean2026.pl
                </p>
            </div>
        </div>
        """
        
        # 1) Сначала сохраняем лид в БД — это источник правды.
        lead = None
        try:
            from core.models import Lead
            lead = Lead.objects.create(
                name=name,
                phone=phone,
                email=email,
                message=message,
                source='website',
                status='new',
                # язык страницы, с которой отправлена форма: на нём отвечает бот
                language=translation.get_language() or 'pl',
                ip_address=client_ip(None, request) or None,
                user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000],
                **attribution_for_request(request),
            )
        except Exception:
            logger.exception('Lead save failed')

        # 2) Письмо админу — best-effort: сбой SMTP не должен терять лид.
        admin_email_sent = False
        try:
            send_mail(
                subject=subject,
                message=text_content,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[settings.ADMIN_EMAIL],
                html_message=html_content,
                fail_silently=False,
            )
            admin_email_sent = True
        except Exception:
            logger.exception(
                'Lead admin email failed (lead=%s)', lead.pk if lead else 'not saved'
            )

        # 3) Telegram владельцу — отдельно от писем.
        telegram_delivered = False
        try:
            from core.telegram import notify_website_lead
            results = notify_website_lead(name, phone, email, message)
            telegram_delivered = any(r.ok for r in results) if results else False
        except Exception:
            logger.exception(
                'Lead Telegram notify failed (lead=%s)', lead.pk if lead else 'not saved'
            )

        # 4) Подтверждение клиенту (на его языке, со ссылкой на бота).
        if lead is not None:
            try:
                send_lead_optin_email(lead)
            except Exception:
                logger.exception('Lead opt-in email failed for lead %s', lead.pk)

        # Ни БД, ни письмо, ни Telegram — только тогда честно просим повторить.
        if lead is None and not admin_email_sent and not telegram_delivered:
            logger.error('Lead delivery failed: no DB row, no admin email, no Telegram')
            return JsonResponse({
                'success': False,
                'error': _('An error occurred. Please try again.')
            }, status=500)

        # lead_id и telegram_url нужны попапу: JS прячет кнопку TG, если ссылки нет
        payload = {'success': True}
        if lead is not None:
            payload['lead_id'] = lead.pk
            try:
                payload['telegram_url'] = build_telegram_url(lead)
            except Exception:
                logger.exception('Lead telegram_url failed for lead %s', lead.pk)
                payload['telegram_url'] = ''
        return JsonResponse(payload)
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'error': _('Invalid data format.')
        }, status=400)
    except Exception:
        logger.exception('Lead form failed')
        return JsonResponse({
            'success': False,
            'error': _('An error occurred. Please try again.')
        }, status=500)


def _jsonld_context(request: HttpRequest, services: Iterable[Any]) -> str:
    """LocalBusiness JSON-LD с абсолютной картинкой и списком обслуживаемых городов."""
    image_url = request.build_absolute_uri(static('images/diorama-poster.webp'))
    areas = City.objects.order_by('name').values_list('name', flat=True)
    return localbusiness_jsonld(services, image_url=image_url, area_served=areas)


def _get_base_context_data(request: HttpRequest | None = None) -> dict[str, Any]:
    """Возвращает базовый контекст для страниц с выбором услуг."""
    data: dict[str, Any] = {
        'main_services': Service.objects.all().prefetch_related('variants'),
        'additional_services': AdditionalService.objects.filter(is_active=True, parent_service__isnull=True),
    }
    if request is not None:
        data['jsonld'] = _jsonld_context(request, Service.objects.filter(is_active=True))
    return data


def _create_or_update_order_summary(request, **kwargs):
    """Создает или обновляет 'order_summary' в сессии."""
    summary_data = {
        'service_id': kwargs.get('service_id'),
        'service_name': kwargs.get('service_name'),
        'is_sqm_based': kwargs.get('is_sqm_based'),
        'is_variant_based': kwargs.get('is_variant_based', False),
        'is_window_service': kwargs.get('is_window_service'),
        'sqm': kwargs.get('sqm', 0),
        'rooms_count': kwargs.get('rooms_count', 0),
        'bathrooms_count': kwargs.get('bathrooms_count', 0),
        'window_count': kwargs.get('window_count', 0),
        'additional_services_details': kwargs.get('additional_services_details', []),
        'estimated_duration_minutes': kwargs.get('estimated_duration_minutes', 0),
        'bring_vacuum': kwargs.get('bring_vacuum', False),
        'is_private_house': kwargs.get('is_private_house', False),
        'has_animals': kwargs.get('has_animals', False),
        'frequency': kwargs.get('frequency', 'one_time'),
        'total_price': float(kwargs.get('total_price', 0.0)),
    }
    request.session['order_summary'] = summary_data


def _add_emblem_context(request: HttpRequest, context: dict) -> dict:
    """Города с доплатой, услуги и признак авторизации для 3D-героя
    (общего для главной и /emblem/)."""
    cities = []
    for name, charge in City.objects.order_by('name').values_list('name', 'delivery_charge'):
        coords = CITY_COORDS.get(name)
        cities.append({
            'name': name,
            'charge': float(charge),
            'lon': coords[0] if coords else None,
            'lat': coords[1] if coords else None,
        })
    context['cities_json'] = json.dumps(cities, ensure_ascii=False)
    context['calc_services'] = [
        {
            'id': s.id, 'name': s.name, 'is_sqm_based': s.is_sqm_based,
            'is_variant_based': s.is_variant_based,
            'is_window': s.is_window_service,
            'base_price': float(s.base_price), 'price_per_sqm': float(s.price_per_sqm),
            'from_price': float(s.from_price),
            'variants': [
                {
                    'id': v.id, 'name': v.name, 'price': float(v.price),
                    'price_description': v.price_description,
                    'is_sqm_based': v.is_sqm_based,
                    'icon': v.icon.url if v.icon else '',
                }
                for v in s.variants.all() if v.is_active
            ] if s.is_variant_based else [],
        }
        for s in Service.objects.filter(is_active=True).prefetch_related('variants')
    ]
    # Доп. услуги с иконками для 3D-калькулятора (цены считает /calculate/).
    # Варианты услуг (parent_service) сюда не попадают — они живут в карточке
    # своей услуги и показываются только при её выборе.
    context['calc_additional'] = [
        {
            'id': a.id, 'name': a.name, 'price': float(a.price),
            'price_description': a.price_description,
            'is_quantity_based': a.is_quantity_based,
            'icon': a.icon.url if a.icon else '',
        }
        for a in AdditionalService.objects.filter(is_active=True, parent_service__isnull=True).order_by('order', 'id')
    ]
    # Мытьё окон: свой счётчик створок и ставка за створку в ящике калькулятора.
    window_service = Service.objects.filter(is_active=True, is_window_service=True).first()
    context['calc_window'] = {
        'id': window_service.id,
        'price_per_window': float(window_service.price_per_sqm),
    } if window_service else None
    # Модификаторы цены: значения для бейджей в обоих калькуляторах.
    # Надбавка за животных редактируется в админке (Site configuration).
    from core.models import SiteConfiguration
    cfg = SiteConfiguration.objects.first()
    animals_surcharge = float(cfg.animals_surcharge) if cfg else 30.0
    context['animals_surcharge'] = animals_surcharge
    context['calc_modifiers'] = {
        'house_multiplier': float(PRIVATE_HOUSE_MULTIPLIER),
        'vacuum_price': float(settings.VACUUM_CLEANER_PRICE),
        'animals_surcharge': animals_surcharge,
    }
    # Иконка животных появляется, когда файл сгенерирован и положен в static.
    animals_icon_path = Path(settings.BASE_DIR) / 'static' / 'images' / 'animals_icon.webp'
    context['animals_icon'] = static('images/animals_icon.webp') if animals_icon_path.exists() else ''
    # Скидки за регулярность — только для авторизованных клиентов
    context['calc_authenticated'] = request.user.is_authenticated
    return context


def index(request: HttpRequest) -> HttpResponse:
    """
    Отображает главную страницу со всеми необходимыми данными.
    """
    # Атрибуция: ссылка калькулятора из бота несёт ?lead=<токен>. Запоминаем
    # лида в сессии (в т.ч. во встроенном браузере Telegram), чтобы заказ
    # потом автоматически отметил его карточку. Мусорный токен тихо игнорируем.
    lead_token = request.GET.get('lead', '')
    if lead_token:
        lead = get_lead_by_token(lead_token)
        if lead:
            request.session['lead_id'] = lead.pk

    main_services = Service.objects.filter(is_window_service=False, is_active=True).prefetch_related('variants')

    # Карточки калькулятора включают мытьё окон: у него свой счётчик створок
    # и свой эндпоинт /calculate-windows/, а не комнаты/площадь/варианты.
    services = Service.objects.filter(is_active=True).prefetch_related('variants')
    additional_services = AdditionalService.objects.filter(is_active=True, parent_service__isnull=True)
    gallery_images = GalleryImage.objects.all()
    reviews = Review.objects.filter(is_active=True)
    cleaning_areas = CleaningArea.objects.all()
    
    window_service = services.filter(is_window_service=True).first()
    context = {
        'main_services': main_services,
        'services': services,
        'window_price_per_window': float(window_service.price_per_sqm) if window_service else 0,
        'additional_services': additional_services,
        'gallery_images': gallery_images,
        'reviews': reviews,
        'vacuum_price': settings.VACUUM_CLEANER_PRICE,
        'cleaning_areas': cleaning_areas,
        'jsonld': _jsonld_context(request, main_services),
    }
    context = _add_emblem_context(request, context)
    return render(request, 'core/index.html', context)


def immersive_3d(request: HttpRequest) -> HttpResponse:
    """Full-page interactive 3D tour; separate route so the homepage stays untouched."""
    return render(request, 'core/immersive.html', _get_base_context_data(request))


def emblem(request: HttpRequest) -> HttpResponse:
    """The 3D experience now lives on the homepage (3D act -> normal site).
    Keep /emblem/ as an alias so old links land on the hybrid, not a dead-end
    standalone page whose only content after the act is a footer."""
    return redirect('index')


def _json_int(value: object) -> int | None:
    """Целое из JSON-поля: None/пусто -> 0; bool/список/словарь -> None."""
    if value is None or value == '':
        return 0
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _json_decimal(value: object) -> Decimal | None:
    """Дробное число из JSON-поля (площадь): None/пусто -> 0, до 0.01 м²."""
    if value is None or value == '':
        return Decimal('0')
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        return None
    try:
        number = Decimal(str(value).replace(',', '.'))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    return number.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


@ratelimit(key=client_ip, rate='30/m', method='POST', block=False)
def calculate_price(request: HttpRequest) -> HttpResponse:
    if getattr(request, 'limited', False):
        return JsonResponse({'error': _('Too many requests. Please try again in a minute.')}, status=429)

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            if not isinstance(data, dict):
                return JsonResponse({'error': 'Некорректные данные'}, status=400)
            service_id = data.get('service_id')
            if isinstance(service_id, bool) or not isinstance(service_id, int) or service_id <= 0:
                return JsonResponse({'error': 'Основная услуга не выбрана'}, status=400)

            # Неактивные и оконные услуги через 3D-калькулятор не считаются.
            base_service = Service.objects.get(id=service_id, is_active=True, is_window_service=False)

            frequency = data.get('frequency', 'one_time')
            if not isinstance(frequency, str) or frequency not in VALID_FREQUENCIES:
                return JsonResponse({'error': 'Некорректные данные'}, status=400)
            # Гость может заказать только разовую уборку — принудительно на сервере.
            if not request.user.is_authenticated:
                frequency = 'one_time'

            additional_services_data = data.get('additional_services', [])
            if not isinstance(additional_services_data, list):
                return JsonResponse({'error': 'Некорректные данные'}, status=400)
            normalized_extras = []
            for item in additional_services_data:
                if not isinstance(item, dict):
                    return JsonResponse({'error': 'Некорректные данные'}, status=400)
                item_id = item.get('id')
                quantity = item.get('quantity', 1)
                if (
                    isinstance(item_id, bool)
                    or not isinstance(item_id, int)
                    or item_id <= 0
                    or isinstance(quantity, bool)
                    or not isinstance(quantity, int)
                    or not 1 <= quantity <= MAX_ADDITIONAL_QUANTITY
                ):
                    return JsonResponse({'error': 'Некорректные данные'}, status=400)
                normalized = {'id': item_id, 'quantity': quantity}
                # Площадь варианта за м² (ковёр): проверяется ниже в ветке
                # вариантов, здесь только сохраняем сырое значение.
                if 'sqm' in item:
                    normalized['sqm'] = item['sqm']
                normalized_extras.append(normalized)
            additional_services_data = normalized_extras
            bring_vacuum = data.get('bring_vacuum', False)
            is_private_house = data.get('is_private_house', False)
            has_animals = data.get('has_animals', False)
            
            total_price = base_service.base_price
            total_duration = base_service.base_duration_minutes
            
            details = {
                'base_service_name': base_service.name,
                'base_price': float(base_service.base_price),
                'price_per_sqm': float(base_service.price_per_sqm),
                'is_sqm_based': base_service.is_sqm_based,
            }
            sqm, rooms_count, bathrooms_count, window_count = 0, 0, 0, 0

            # Варианты (химчистка) считаем ниже в цикле доп. услуг: цена целиком
            # из выбранных позиций, счётчики комнат/площади не используются.
            variant_map = {}
            if base_service.is_variant_based:
                variant_map = {v.id: v for v in base_service.variants.filter(is_active=True)}
                details['is_variant_based'] = True

            if base_service.is_sqm_based and not base_service.is_variant_based:
                sqm_value = _json_decimal(data.get('sqm'))
                if sqm_value is None or not MIN_SQM <= sqm_value <= MAX_SQM:
                    return JsonResponse({'error': 'Некорректные данные'}, status=400)
                sqm = sqm_value
                sqm_price = (sqm * base_service.price_per_sqm).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                total_price += sqm_price
                details.update({'sqm': float(sqm), 'sqm_price': float(sqm_price)})
                if base_service.duration_per_sqm > 0:
                    total_duration += int(sqm * base_service.duration_per_sqm)
            elif not base_service.is_variant_based:
                rooms_value = _json_int(data.get('rooms', 1))
                bathrooms_value = _json_int(data.get('bathrooms', 1))
                if (
                    rooms_value is None
                    or bathrooms_value is None
                    or not 1 <= rooms_value <= MAX_ROOMS
                    or not 1 <= bathrooms_value <= MAX_BATHROOMS
                ):
                    return JsonResponse({'error': 'Некорректные данные'}, status=400)
                rooms_count = rooms_value
                bathrooms_count = bathrooms_value
                rooms_price = max(0, rooms_count - 1) * base_service.price_per_room
                bathrooms_price = max(0, bathrooms_count - 1) * base_service.price_per_bathroom
                total_price += rooms_price + bathrooms_price
                total_duration += max(0, rooms_count - 1) * ADDITIONAL_ROOM_DURATION_MINUTES + max(0, bathrooms_count - 1) * ADDITIONAL_BATHROOM_DURATION_MINUTES
                details.update({'rooms_count': rooms_count, 'bathrooms_count': bathrooms_count, 'rooms_bathrooms_price': float(rooms_price + bathrooms_price)})

            additional_services_price = Decimal('0.00')
            additional_services_names = []
            variant_price = Decimal('0.00')
            variant_names = []
            additional_services_details_for_session = []
            has_variant = False
            if additional_services_data:
                service_ids = [item['id'] for item in additional_services_data]
                # Варианты чужих услуг не должны становиться обычными доп.
                # услугами: в общий список берём только строки без родителя.
                add_services = AdditionalService.objects.filter(
                    id__in=service_ids, is_active=True, parent_service__isnull=True)
                services_map = {s.id: s for s in add_services}

                for item in additional_services_data:
                    quantity = item['quantity']
                    variant_obj = variant_map.get(item['id'])
                    if variant_obj is not None:
                        has_variant = True
                        service_obj = variant_obj
                        if variant_obj.is_sqm_based:
                            sqm_value = _json_decimal(item.get('sqm'))
                            if sqm_value is None or not MIN_VARIANT_SQM <= sqm_value <= MAX_SQM:
                                return JsonResponse({'error': 'Некорректные данные'}, status=400)
                            item_price = (variant_obj.price * sqm_value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                            item_duration = variant_obj.duration_minutes
                            # Дробные м² — через запятую, как весь сайт; без хвостовых нулей.
                            sqm_text = format(sqm_value.normalize(), 'f').replace('.', ',')
                            name = f"{variant_obj.name} ({sqm_text} m²)"
                            detail_quantity = 1
                        else:
                            item_price = variant_obj.price * quantity
                            item_duration = variant_obj.duration_minutes * quantity
                            name = str(variant_obj.name)
                            if quantity > 1:
                                name += f" (x{quantity})"
                            detail_quantity = quantity
                    else:
                        service_obj = services_map.get(item['id'])
                        if service_obj is None:
                            continue
                        item_price = service_obj.price * quantity
                        item_duration = service_obj.duration_minutes * quantity
                        name = str(service_obj.name)
                        if quantity > 1:
                            name += f" (x{quantity})"
                        detail_quantity = quantity

                    # Варианты и обычные доп. услуги показываем в калькуляторе
                    # раздельно; в сессию заказа обе группы идут одним списком.
                    if variant_obj is not None:
                        variant_price += item_price
                        variant_names.append(name)
                    else:
                        additional_services_price += item_price
                        additional_services_names.append(name)
                    total_duration += item_duration

                    additional_services_details_for_session.append({
                        'id': service_obj.id,
                        'name': name,
                        'price': float(service_obj.price),
                        'quantity': detail_quantity
                    })

            if base_service.is_variant_based and not has_variant:
                return JsonResponse({'error': _('Please choose at least one variant.')}, status=400)

            total_price += additional_services_price + variant_price
            details.update({
                'additional_services_names': additional_services_names,
                'additional_services_price': float(additional_services_price),
                'variant_names': variant_names,
                'variant_price': float(variant_price),
                'formatted_duration': format_duration(total_duration),
            })

            from core.models import SiteConfiguration
            site_config = SiteConfiguration.objects.first()

            vacuum_price = Decimal(str(settings.VACUUM_CLEANER_PRICE)) if bring_vacuum else Decimal('0.00')
            total_price += vacuum_price
            details['vacuum_price'] = float(vacuum_price)

            # Надбавка за животных — редактируется в админке (Site configuration).
            animals_price = (
                Decimal(str(site_config.animals_surcharge))
                if has_animals and site_config else Decimal('0.00')
            )
            total_price += animals_price
            details['animals_price'] = float(animals_price)

            house_multiplier = PRIVATE_HOUSE_MULTIPLIER if is_private_house else Decimal('1.0')
            total_price *= house_multiplier
            details['house_multiplier'] = float(house_multiplier)
            details['frequency'] = frequency

            # Скидка за подписку
            discount_map = {'weekly': DISCOUNT_WEEKLY, 'bi_weekly': DISCOUNT_BI_WEEKLY, 'monthly': DISCOUNT_MONTHLY}
            # Бизнес-правило: скидки за регулярность доступны только
            # зарегистрированным клиентам; аноним всегда платит как за разовый визит
            subscription_discount = (
                discount_map.get(frequency, Decimal('0.00'))
                if request.user.is_authenticated
                else Decimal('0.00')
            )
            
            # Скидка для новых клиентов (25%)
            DISCOUNT_NEW_CLIENT = Decimal('0.25')
            MAX_COMBINED_DISCOUNT = Decimal('0.30')
            
            new_client_discount = Decimal('0.00')
            is_new_client = False
            
            # Проверяем включена ли скидка в настройках (site_config уже получен выше)
            discount_enabled = site_config.new_client_discount_enabled if site_config else True

            if discount_enabled and request.user.is_authenticated:
                try:
                    profile = request.user.profile
                    if profile.is_new_client:
                        is_new_client = True
                        new_client_discount = DISCOUNT_NEW_CLIENT
                except Profile.DoesNotExist:
                    # Профиль создаётся при первом заказе/регистрации — это ожидаемый случай
                    pass
            
            # Комбинируем скидки (максимум 30%)
            combined_discount = min(subscription_discount + new_client_discount, MAX_COMBINED_DISCOUNT)
            
            price_before_discount = total_price
            discount_amount = total_price * combined_discount
            final_price = total_price - discount_amount
            
            _create_or_update_order_summary(
                request, service_id=base_service.id, service_name=str(base_service.name),
                is_sqm_based=base_service.is_sqm_based, is_variant_based=base_service.is_variant_based,
                is_window_service=base_service.is_window_service,
                sqm=float(sqm), rooms_count=rooms_count, bathrooms_count=bathrooms_count,
                additional_services_details=additional_services_details_for_session,
                estimated_duration_minutes=total_duration, bring_vacuum=bring_vacuum,
                is_private_house=is_private_house, has_animals=has_animals,
                frequency=frequency, total_price=final_price
            )

            return JsonResponse({
                'total_price': float(final_price), 
                'base_total': float(price_before_discount), 
                'discount_amount': float(discount_amount), 
                'is_new_client': is_new_client,
                'details': details
            })
        
        except Service.DoesNotExist:
            return JsonResponse({'error': 'Основная услуга не найдена'}, status=404)
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Data error in calculate_price: {e}")
            return JsonResponse({'error': 'Некорректные данные'}, status=400)
        except Exception as e:
            logger.exception("Unhandled error in calculate_price")
            return JsonResponse({'error': _("Произошла непредвиденная ошибка.")}, status=500)
            
    return JsonResponse({'error': 'Неверный метод запроса'}, status=405)


def window_cleaning_view(request):
    try:
        window_service = Service.objects.get(is_window_service=True)
        return render(request, 'core/windows.html', {
            'service': window_service,
            'jsonld': _jsonld_context(request, Service.objects.filter(is_active=True)),
        })
    except Service.DoesNotExist:
        logger.warning("No window cleaning service found, redirecting to index.")
        messages.error(request, _("Window cleaning service is currently unavailable."))
        return redirect('index')


@ratelimit(key=client_ip, rate='30/m', method='POST', block=False)
def calculate_window_price(request):
    if getattr(request, 'limited', False):
        return JsonResponse({'error': _('Too many requests. Please try again in a minute.')}, status=429)

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            service_id = data.get('service_id')
            window_count = int(data.get('window_count', 1))
            if window_count <= 0: window_count = 1
            if window_count > MAX_WINDOWS:
                return JsonResponse({'error': 'Некорректные данные'}, status=400)

            # Только активная оконная услуга: деактивированную нельзя
            # заказать в обход страницы (паритет с calculate_price).
            service = Service.objects.get(id=service_id, is_active=True, is_window_service=True)
            total_price = Decimal(window_count) * service.price_per_sqm
            
            _create_or_update_order_summary(
                request, service_id=service.id, service_name=str(service.name),
                is_sqm_based=service.is_sqm_based, is_window_service=True,
                window_count=window_count, total_price=total_price
            )
            
            # details — для общего рендера итога в классическом калькуляторе:
            # у окон нет комнат/доп. услуг, базовая строка = вся сумма заказа.
            return JsonResponse({
                'total_price': float(total_price),
                'price_per_window': float(service.price_per_sqm),
                'details': {
                    'base_service_name': str(service.name),
                    'base_price': float(total_price),
                    'is_window': True,
                    'window_count': window_count,
                    'rooms_count': 0,
                    'bathrooms_count': 0,
                    'additional_services_names': [],
                    'additional_services_price': 0.0,
                    'variant_names': [],
                    'variant_price': 0.0,
                    'formatted_duration': format_duration(service.base_duration_minutes),
                },
            })
        except Service.DoesNotExist:
            return JsonResponse({'error': 'Услуга по мытью окон не найдена'}, status=404)
        except (json.JSONDecodeError, ValueError):
            return JsonResponse({'error': 'Некорректные данные'}, status=400)
        except Exception as e:
            logger.exception("Unhandled error in calculate_window_price")
            return JsonResponse({'error': _("Произошла непредвиденная ошибка.")}, status=500)
    return JsonResponse({'error': 'Неверный метод запроса'}, status=405)


def services_view(request: HttpRequest) -> HttpResponse:
    return render(request, 'core/services.html', _get_base_context_data(request))


def pricing_view(request: HttpRequest) -> HttpResponse:
    return render(request, 'core/pricing.html', _get_base_context_data(request))


def about_view(request: HttpRequest) -> HttpResponse:
    services = Service.objects.filter(is_active=True)
    return render(request, 'core/about.html', {'jsonld': _jsonld_context(request, services)})


def kitchen_cleaning_view(request):
    try:
        kitchen_service = Service.objects.get(slug='kitchen-cleaning')
        base_price = kitchen_service.base_price
    except Service.DoesNotExist:
        logger.warning("Service with slug 'kitchen-cleaning' not found. Using default values.")
        kitchen_service, base_price = None, Decimal('229.00')

    features = KitchenCleaningFeature.objects.all().order_by('order')
    additional_services = AdditionalService.objects.filter(is_active=True, is_for_kitchen=True).order_by('order')
    
    context = {
        'kitchen_service': kitchen_service, 'features': features,
        'base_price': base_price, 'additional_services': additional_services,
        'jsonld': _jsonld_context(request, Service.objects.filter(is_active=True)),
    }
    return render(request, 'core/kitchen_cleaning.html', context)


def start_order_from_list(request):
    if request.method == 'POST':
        main_service_id = request.POST.get('main_service')
        additional_services_ids = request.POST.getlist('additional_services')

        if not main_service_id:
            messages.error(request, _("Please select a main cleaning service."))
            return redirect(safe_referer(request))

        try:
            main_service = get_object_or_404(Service, id=main_service_id, is_active=True)
            
            total_price = main_service.base_price
            total_duration = main_service.base_duration_minutes
            
            additional_services_details = []
            if additional_services_ids:
                additional_services = AdditionalService.objects.filter(id__in=additional_services_ids)
                for s in additional_services:
                    total_price += s.price
                    total_duration += s.duration_minutes
                    additional_services_details.append({
                        'id': s.id, 'name': str(s.name), 'price': float(s.price), 'quantity': 1
                    })
            
            _create_or_update_order_summary(
                request, service_id=main_service.id, service_name=str(main_service.name),
                is_sqm_based=main_service.is_sqm_based, is_window_service=main_service.is_window_service,
                additional_services_details=additional_services_details,
                estimated_duration_minutes=total_duration, total_price=total_price
            )
            return redirect(reverse('orders:order_create'))
        except Exception as e:
            logger.exception("Unhandled error in start_order_from_list")
            messages.error(request, _("An unexpected error occurred while starting your order."))
        return redirect(request.META.get('HTTP_REFERER', 'index'))
    return redirect('index')

def privacy_policy_view(request):
    """Страница политики конфиденциальности."""
    return render(request, 'core/legal/privacy_policy.html')


def terms_view(request):
    """Страница правил и условий."""
    return render(request, 'core/legal/terms.html')    
