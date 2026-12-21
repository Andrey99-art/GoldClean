# ПУТЬ: cleaning_service/core/migrations/0024_siteconfig_telegram_https.py
# КОНТЕКСТ: ссылка на Telegram в SiteConfiguration хранилась с http:// —
# согласованно с остальными соцссылками переводим на https://.
# Matched-pair: любое другое значение Анны в админке не трогаем.

from django.db import migrations

OLD_LINK = 'http://t.me/GoldClean2026'
NEW_LINK = 'https://t.me/GoldClean2026'


def forwards(apps, schema_editor):
    SiteConfiguration = apps.get_model('core', 'SiteConfiguration')
    SiteConfiguration.objects.filter(telegram_link=OLD_LINK).update(telegram_link=NEW_LINK)


def backwards(apps, schema_editor):
    SiteConfiguration = apps.get_model('core', 'SiteConfiguration')
    SiteConfiguration.objects.filter(telegram_link=NEW_LINK).update(telegram_link=OLD_LINK)


class Migration(migrations.Migration):
    dependencies = [('core', '0023_lead_gclid_lead_utm_campaign_lead_utm_content_and_more')]
    operations = [migrations.RunPython(forwards, backwards)]
