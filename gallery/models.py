from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.image_pipeline import to_webp

class GalleryImage(models.Model):
    title = models.CharField(max_length=100, verbose_name=_("Title / Description"))
    before_image = models.ImageField(upload_to='gallery/before/', verbose_name=_("'Before' Image"))
    after_image = models.ImageField(upload_to='gallery/after/', verbose_name=_("'After' Image"))
    order = models.PositiveIntegerField(default=0, blank=False, null=False, verbose_name=_("Display Order"))

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs) -> None:
        is_new = self._state.adding
        super().save(*args, **kwargs)
        # Только при создании: повторное пережатие JPEG теряет качество,
        # старые файлы конвертирует команда compress_media
        if is_new:
            for field_name in ('before_image', 'after_image'):
                field = getattr(self, field_name)
                if not field:
                    continue
                new_path = to_webp(field.path)
                if new_path != field.path:
                    setattr(self, field_name, Path(new_path).relative_to(settings.MEDIA_ROOT).as_posix())
                    super().save(update_fields=[field_name])

    class Meta:
        verbose_name = _("Gallery Image")
        verbose_name_plural = _("Gallery Images")
        ordering = ['order']