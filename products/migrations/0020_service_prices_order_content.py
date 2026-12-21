# ПУТЬ: cleaning_service/products/migrations/0020_service_prices_order_content.py
# КОНТЕКСТ: контент-правки, одобренные Анной 2026-12-21:
# 1) единственная цена с копейками 219,99 → 220 zł («цена с копейками выглядит дёшево»);
# 2) порядок услуг: Стандарт → Генеральная → После ремонта → Кухня → Окна →
#    Организация индивидуального пространства (последней, как просила Анна);
# 3) имя доп. услуги №15 — согласованное именное «Czyszczenie …» (ru/uk аналогично).
# ВАЖНО: short_description/name — переведённые поля modeltranslation: текст
# живёт и в базовой колонке, и в языковых, поэтому правим ВСЕ колонки, каждую
# своим языковым фрагментом (двойные пробелы «От  219» — как в тексте Анны,
# меняем только число). Все правки matched-pair — правки Анны не перетираются.

from decimal import Decimal

from django.db import migrations
from django.db.models import Value
from django.db.models.functions import Replace

# pk услуги → позиция в списке (одобренный Анной порядок 2026-12-21)
ORDER_AFTER = {1: 1, 2: 2, 3: 3, 5: 4, 6: 5, 4: 6}

# (старый фрагмент, новый фрагмент) для каждой языковой версии описания
PRICE_FRAGMENTS = [
    ('Od 219 złotych.', 'Od 220 złotych.'),
    ('From 219 PLN.', 'From 220 PLN.'),
    ('От  219 злотых.', 'От  220 злотых.'),
    ('Від  219 злотих.', 'Від  220 злотих.'),
]
DESC_COLUMNS = (
    'short_description', 'short_description_pl', 'short_description_en',
    'short_description_ru', 'short_description_uk',
)

# (колонка, старое имя, новое имя) — единый именной стиль доп. услуги №15
NAME_FIXES = [
    ('name', 'Umyć kuchenkę mikrofalową', 'Czyszczenie kuchenki mikrofalowej'),
    ('name_pl', 'Umyć kuchenkę mikrofalową', 'Czyszczenie kuchenki mikrofalowej'),
    ('name_ru', 'Помыть микроволновку', 'Чистка микроволновки'),
    ('name_uk', 'Почистити мікрохвильовку', 'Чистка мікрохвильовки'),
]


def _fix_descriptions(Service, fragments):
    for column in DESC_COLUMNS:
        for old, new in fragments:
            Service.objects.filter(
                pk=1, **{f'{column}__contains': old}
            ).update(**{column: Replace(column, Value(old), Value(new))})


def forwards(apps, schema_editor):
    Service = apps.get_model('products', 'Service')
    Service.objects.filter(pk=1, base_price=Decimal('219.99')).update(base_price=Decimal('220.00'))
    _fix_descriptions(Service, PRICE_FRAGMENTS)
    for pk, order in ORDER_AFTER.items():
        Service.objects.filter(pk=pk).update(order=order)
    AdditionalService = apps.get_model('products', 'AdditionalService')
    for column, old, new in NAME_FIXES:
        AdditionalService.objects.filter(pk=15, **{column: old}).update(**{column: new})


def backwards(apps, schema_editor):
    # Порядок назад не возвращаем: до правки почти все стояли на 0 и
    # сортировка внутри была нестабильной — осмысленного «как было» нет.
    Service = apps.get_model('products', 'Service')
    Service.objects.filter(pk=1, base_price=Decimal('220.00')).update(base_price=Decimal('219.99'))
    _fix_descriptions(Service, [(new, old) for old, new in PRICE_FRAGMENTS])
    AdditionalService = apps.get_model('products', 'AdditionalService')
    for column, old, new in NAME_FIXES:
        AdditionalService.objects.filter(pk=15, **{column: new}).update(**{column: old})


class Migration(migrations.Migration):
    dependencies = [('products', '0019_service_duration_per_sqm')]
    operations = [migrations.RunPython(forwards, backwards)]
