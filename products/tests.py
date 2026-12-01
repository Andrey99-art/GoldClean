import io
import tempfile
from decimal import Decimal
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import AdditionalService


def _png(width: int, height: int) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new('RGB', (width, height), 'gold').save(buffer, 'PNG')
    return SimpleUploadedFile('icon.png', buffer.getvalue(), content_type='image/png')


class ServiceIconWebpTest(TestCase):
    def test_icon_is_converted_and_downscaled(self) -> None:
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            service = AdditionalService.objects.create(
                name='Fridge',
                price=Decimal('50.00'),
                icon=_png(400, 400),
            )
            self.assertTrue(service.icon.name.endswith('.webp'))
            self.assertTrue(Path(service.icon.path).exists())
            with Image.open(service.icon.path) as stored:
                self.assertLessEqual(max(stored.size), 96)
