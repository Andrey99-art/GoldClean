"""Сжатие уже загруженных изображений. Запуск (на сервере): manage.py compress_media."""

from django.core.management.base import BaseCommand

from core.image_pipeline import compress_image
from core.models import CleaningArea
from gallery.models import GalleryImage


class Command(BaseCommand):
    help = 'Сжимает существующие загруженные изображения до 1600px'

    def handle(self, *args, **options) -> None:
        for image in GalleryImage.objects.all():
            for field in (image.before_image, image.after_image):
                if field:
                    compress_image(field.path)
                    self.stdout.write(f'compressed {field.name}')
        for area in CleaningArea.objects.all():
            if area.image:
                compress_image(area.image.path)
                self.stdout.write(f'compressed {area.image.name}')
