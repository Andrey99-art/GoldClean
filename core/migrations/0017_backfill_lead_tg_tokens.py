from django.db import migrations

import secrets


def backfill_tokens(apps, schema_editor) -> None:
    """Токены deep-link существующим лидам: без них старые заявки
    не смогут открыть бота по ссылке из письма."""
    Lead = apps.get_model('core', 'Lead')
    # Коллизии ловим по множеству занятых значений, а не через IntegrityError:
    # в Postgres упавшая вставка ломает всю транзакцию миграции.
    existing = set(Lead.objects.exclude(tg_token__isnull=True).values_list('tg_token', flat=True))
    leads = list(Lead.objects.filter(tg_token__isnull=True))
    for lead in leads:
        token = secrets.token_urlsafe(16)
        while token in existing:
            token = secrets.token_urlsafe(16)
        existing.add(token)
        lead.tg_token = token
    if leads:
        Lead.objects.bulk_update(leads, ['tg_token'])


def noop(apps, schema_editor) -> None:
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0016_lead_language_lead_tg_chat_id_lead_tg_choices_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_tokens, noop),
    ]
