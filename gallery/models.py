from django.db import models
from django.utils.translation import gettext_lazy as _

from core.image_pipeline import compress_image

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
        # Только при создании: повторное пережатие JPEG при каждом save теряет качество,
        # заменённые файлы сжимает команда compress_media
        if is_new:
            for field in (self.before_image, self.after_image):
                if field:
                    compress_image(field.path)

    class Meta:
        verbose_name = _("Gallery Image")
        verbose_name_plural = _("Gallery Images")
        ordering = ['order']