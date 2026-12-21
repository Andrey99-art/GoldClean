# ПУТЬ: cleaning_service/reviews/migrations/0009_hide_duplicate_reviews.py
# КОНТЕКСТ: ревью-дубликаты (видел клиент в ревью от 2026-12-20: «два отзыва
# повторяются в конце»): одни и те же тексты были добавлены повторно.
# Правило: в каждой группе активных отзывов с одинаковым текстом остаётся
# самый старый, остальные скрываются. Привязка к pk сознательно не используется
# — на проде номера строк могут отличаться от локальных.

from django.db import migrations
from django.db.models import Count


def forwards(apps, schema_editor):
    Review = apps.get_model('reviews', 'Review')
    duplicated = (
        Review.objects.filter(is_active=True)
        .values('text')
        .annotate(total=Count('id'))
        .filter(total__gt=1)
    )
    for group in duplicated:
        # старейший отзыв-оригинал остаётся видимым, поздние копии гасим
        active = Review.objects.filter(text=group['text'], is_active=True).order_by('created_at', 'pk')
        original = active.first()
        if original is not None:
            active.exclude(pk=original.pk).update(is_active=False)


def backwards(apps, schema_editor):
    # Обратная миграция не знает, какие из пар были копиями: вернуть
    # вручную в админке (is_active у скрытых строк).
    pass


class Migration(migrations.Migration):
    dependencies = [('reviews', '0008_review_show_date')]
    operations = [migrations.RunPython(forwards, backwards)]
