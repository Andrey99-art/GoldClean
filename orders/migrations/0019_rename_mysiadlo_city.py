# ПУТЬ: cleaning_service/orders/migrations/0019_rename_mysiadlo_city.py
# КОНТЕКСТ: опечатка в названии города из сид-миграции 0010:
# «Mysłiadło» → правильное «Mysiadło». Кодовые карты (CITY_COORDS в
# core/views.py, TOWN_MARKER в emblem.js) правятся тем же раундом.
# Matched-pair: если Анна уже поправила название в админке — миграция молчит.

from django.db import migrations


def forwards(apps, schema_editor):
    City = apps.get_model('orders', 'City')
    City.objects.filter(name='Mysłiadło').update(name='Mysiadło')


def backwards(apps, schema_editor):
    City = apps.get_model('orders', 'City')
    City.objects.filter(name='Mysiadło').update(name='Mysłiadło')


class Migration(migrations.Migration):
    dependencies = [('orders', '0018_order_gclid_order_utm_campaign_order_utm_content_and_more')]
    operations = [migrations.RunPython(forwards, backwards)]
