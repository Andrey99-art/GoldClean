import io
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import GalleryImage


def _jpeg(width: int, height: int) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new('RGB', (width, height), 'red').save(buffer, 'JPEG')
    return SimpleUploadedFile('big.jpg', buffer.getvalue(), content_type='image/jpeg')


class GalleryCompressionTest(TestCase):
    def test_upload_is_converted_to_webp_and_downscaled(self) -> None:
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            image = GalleryImage.objects.create(
                title='Big',
                before_image=_jpeg(3000, 2000),
                after_image=_jpeg(1000, 800),
            )
            self.assertTrue(image.before_image.name.endswith('.webp'))
            self.assertTrue(Path(image.before_image.path).exists())
            with Image.open(image.before_image.path) as stored:
                self.assertLessEqual(max(stored.size), 1600)
