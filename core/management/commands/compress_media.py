"""Конвертация уже загруженных изображений в WebP. Запуск (на сервере): manage.py compress_media."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import models

from core.image_pipeline import to_webp
from core.models import CleaningArea
from gallery.models import GalleryImage
from products.models import AdditionalService


class Command(BaseCommand):
    help = 'Конвертирует загруженные изображения в WebP и обновляет ссылки в БД'

    def handle(self, *args, **options) -> None:
        for image in GalleryImage.objects.all():
            for field_name in ('before_image', 'after_image'):
                self._convert(image, field_name)
        for area in CleaningArea.objects.all():
            self._convert(area, 'image')
        # Иконки доп. услуг показываются 48px — 96px хватает с запасом на retina
        for service in AdditionalService.objects.exclude(icon=''):
            self._convert(service, 'icon', max_size=96)

    def _convert(self, instance: models.Model, field_name: str, max_size: int = 1600) -> None:
        field = getattr(instance, field_name)
        if not field:
            return
        old_path = Path(field.path)
        if old_path.suffix.lower() == '.webp':
            return
        new_path = to_webp(str(old_path), max_size=max_size)
        relative = Path(new_path).relative_to(settings.MEDIA_ROOT).as_posix()
        setattr(instance, field_name, relative)
        instance.save(update_fields=[field_name])
        self.stdout.write(
            f'{old_path.name} -> {relative} '
            f'({old_path.stat().st_size // 1024} KB -> {Path(new_path).stat().st_size // 1024} KB)'
        )
