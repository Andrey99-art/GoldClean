# ПУТЬ: cleaning_service/products/migrations/0022_chemical_cleaning_service_variants.py
# КОНТЕКСТ: новая услуга «Pranie chemiczne» (химчистка мебели) по прайсу Анны
# от 2026-12-22: 12 вариантов — диваны, матрасы, ковёр (за м²), стулья, кресла.
# Варианты — строки AdditionalService с parent_service: показываются только
# при выборе этой услуги; существующие услуги и доп. услуги не трогаем.
# ВАЖНО: name/price_description — переведённые поля modeltranslation, текст
# живёт и в базовой колонке (pl), и в языковых — заполняем ВСЕ колонки.
# Порядок: вставляем услугу перед «Организацией» (позиция 6), сдвигая всех
# с order >= 6 на +1 — без привязки к pk, переживает лишние строки на проде.
# Все правки matched-pair: откат удаляет услугу с вариантами и возвращает сдвиг.

import shutil
from decimal import Decimal
from pathlib import Path

from django.db import migrations
from django.db.models import F

SLUG = 'pranie-chemiczne'
INSERT_ORDER = 6

SERVICE_NAMES = {
    'pl': 'Pranie chemiczne',
    'en': 'Dry cleaning',
    'ru': 'Химчистка',
    'uk': 'Хімчистка',
}
SERVICE_DESCRIPTIONS = {
    'pl': 'Pranie ekstrakcyjne sof, materacy, dywanów i krzeseł — u Ciebie w domu.',
    'en': 'Extraction cleaning of sofas, mattresses, carpets and chairs — at your home.',
    'ru': 'Экстракторная чистка диванов, матрасов, ковров и стульев — у вас дома.',
    'uk': 'Екстракторне чищення диванів, матраців, килимів і стільців — у вас вдома.',
}

PRICE_DESCRIPTIONS = {
    'item': {'pl': 'za szt', 'en': 'per item', 'ru': 'за шт', 'uk': 'за шт'},
    'sqm': {'pl': 'za m²', 'en': 'per m²', 'ru': 'за м²', 'uk': 'за м²'},
}

# Прайс Анны 2026-12-22: (имена по языкам, цена, тип цены, за м², минуты).
# Минуты — стартовая оценка для блокировки слотов; Анна правит в админке.
VARIANTS = [
    ({'pl': 'Pranie chemiczne sofy dwuosobowej',
      'en': 'Sofa dry cleaning (2-seater)',
      'ru': 'Химчистка двухместного дивана',
      'uk': 'Хімчистка двомісного дивана'}, Decimal('220.00'), 'item', False, 90),
    ({'pl': 'Pranie chemiczne sofy trzyosobowej',
      'en': 'Sofa dry cleaning (3-seater)',
      'ru': 'Химчистка трёхместного дивана',
      'uk': 'Хімчистка тримісного дивана'}, Decimal('240.00'), 'item', False, 100),
    ({'pl': 'Pranie chemiczne sofy narożnej (4 os.)',
      'en': 'Corner sofa dry cleaning (4 seats)',
      'ru': 'Химчистка углового дивана (4 места)',
      'uk': 'Хімчистка кутового дивана (4 місця)'}, Decimal('250.00'), 'item', False, 120),
    ({'pl': 'Pranie chemiczne sofy narożnej (5–6 os.)',
      'en': 'Corner sofa dry cleaning (5–6 seats)',
      'ru': 'Химчистка углового дивана (5–6 мест)',
      'uk': 'Хімчистка кутового дивана (5–6 місць)'}, Decimal('270.00'), 'item', False, 140),
    ({'pl': 'Pranie chemiczne sofy narożnej (7+ os.)',
      'en': 'Corner sofa dry cleaning (7+ seats)',
      'ru': 'Химчистка углового дивана (7+ мест)',
      'uk': 'Хімчистка кутового дивана (7+ місць)'}, Decimal('300.00'), 'item', False, 160),
    ({'pl': 'Pranie chemiczne materaca pojedynczego',
      'en': 'Single mattress dry cleaning',
      'ru': 'Химчистка односпального матраса',
      'uk': 'Хімчистка односпального матраца'}, Decimal('130.00'), 'item', False, 45),
    ({'pl': 'Pranie chemiczne materaca pojedynczego (obustronne)',
      'en': 'Single mattress dry cleaning (both sides)',
      'ru': 'Химчистка односпального матраса (с двух сторон)',
      'uk': 'Хімчистка односпального матраца (з двох боків)'}, Decimal('170.00'), 'item', False, 60),
    ({'pl': 'Pranie chemiczne materaca podwójnego',
      'en': 'Double mattress dry cleaning',
      'ru': 'Химчистка двуспального матраса',
      'uk': 'Хімчистка двоспального матраца'}, Decimal('300.00'), 'item', False, 90),
    ({'pl': 'Pranie chemiczne dywanu',
      'en': 'Carpet dry cleaning',
      'ru': 'Химчистка ковра',
      'uk': 'Хімчистка килима'}, Decimal('16.00'), 'sqm', True, 60),
    ({'pl': 'Pranie chemiczne krzeseł, taboretów',
      'en': 'Chair / stool dry cleaning',
      'ru': 'Химчистка стульев, табуретов',
      'uk': 'Хімчистка стільців, табуретів'}, Decimal('30.00'), 'item', False, 15),
    ({'pl': 'Pranie chemiczne krzesła biurowego',
      'en': 'Office chair dry cleaning',
      'ru': 'Химчистка офисного кресла',
      'uk': 'Хімчистка офісного крісла'}, Decimal('30.00'), 'item', False, 15),
    ({'pl': 'Pranie chemiczne fotela',
      'en': 'Armchair dry cleaning',
      'ru': 'Химчистка кресла',
      'uk': 'Хімчистка крісла'}, Decimal('50.00'), 'item', False, 40),
]


# Иконки-медальоны (Qwen Image, стиль сайта) лежат в static — они в git.
# В media их копирует эта миграция: media не коммитится, но на проде после
# pull+migrate иконки оказываются на месте без ручной загрузки в админке.
ICON_SLUGS = [
    'sofa', 'sofa', 'corner-sofa', 'corner-sofa', 'corner-sofa',
    'mattress', 'mattress', 'mattress', 'carpet', 'chair', 'office-chair', 'armchair',
]


def _install_icon(slug):
    from django.conf import settings
    src = Path(settings.BASE_DIR) / 'static' / 'images' / 'chemical_icons' / f'{slug}.webp'
    if not src.exists():
        return None
    dst_dir = Path(settings.MEDIA_ROOT) / 'service_icons'
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / f'{slug}.webp'
    if not dst.exists():
        shutil.copyfile(src, dst)
    return f'service_icons/{slug}.webp'


def forwards(apps, schema_editor):
    Service = apps.get_model('products', 'Service')
    AdditionalService = apps.get_model('products', 'AdditionalService')
    if Service.objects.filter(slug=SLUG).exists():
        return
    Service.objects.filter(order__gte=INSERT_ORDER).update(order=F('order') + 1)
    service = Service.objects.create(
        slug=SLUG,
        name=SERVICE_NAMES['pl'],
        short_description=SERVICE_DESCRIPTIONS['pl'],
        base_price=Decimal('0.00'),
        price_per_room=Decimal('0.00'),
        price_per_bathroom=Decimal('0.00'),
        is_sqm_based=False,
        is_window_service=False,
        is_variant_based=True,
        base_duration_minutes=30,
        duration_per_sqm=0,
        order=INSERT_ORDER,
        is_active=True,
        **{f'name_{lang}': text for lang, text in SERVICE_NAMES.items()},
        **{f'short_description_{lang}': text for lang, text in SERVICE_DESCRIPTIONS.items()},
    )
    for position, (names, price, kind, is_sqm, minutes) in enumerate(VARIANTS, start=1):
        descriptions = PRICE_DESCRIPTIONS[kind]
        variant = AdditionalService.objects.create(
            parent_service=service,
            name=names['pl'],
            price=price,
            price_description=descriptions['pl'],
            is_quantity_based=not is_sqm,
            is_sqm_based=is_sqm,
            is_for_kitchen=False,
            order=position,
            is_active=True,
            duration_minutes=minutes,
            **{f'name_{lang}': text for lang, text in names.items()},
            **{f'price_description_{lang}': text for lang, text in descriptions.items()},
        )
        icon_name = _install_icon(ICON_SLUGS[position - 1])
        if icon_name:
            variant.icon.name = icon_name
            variant.save(update_fields=['icon'])


def backwards(apps, schema_editor):
    Service = apps.get_model('products', 'Service')
    # Варианты удаляются каскадом вместе с родителем. Скопированные в media
    # иконки не трогаем: это зона загрузок, файл мог быть заменён Анной.
    Service.objects.filter(slug=SLUG).delete()
    Service.objects.filter(order__gt=INSERT_ORDER).update(order=F('order') - 1)


class Migration(migrations.Migration):
    dependencies = [('products', '0021_additionalservice_is_sqm_based_and_more')]
    operations = [migrations.RunPython(forwards, backwards)]