# File: products/models.py

from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.image_pipeline import to_webp

class Service(models.Model):    
    # ... (эта модель остается без изменений)
    name = models.CharField(max_length=100, verbose_name=_("Service Name"))
    short_description = models.TextField(_("Short Description"), max_length=200, blank=True, help_text=_("A brief description for service cards, max 200 characters."))
    slug = models.SlugField(_("Slug"), max_length=100, unique=True, null=True, blank=True, help_text=_("A unique slug for the service URL, e.g., 'kitchen-cleaning'"))
    base_price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Base Price"))
    price_per_room = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Price per extra room"))
    price_per_bathroom = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Price per extra bathroom"))
    base_duration_minutes = models.PositiveIntegerField(default=60, verbose_name=_("Base duration (minutes)"))
    duration_per_sqm = models.PositiveIntegerField(default=0, verbose_name=_("Duration per m² (minutes)"),help_text=_("Additional minutes per square meter. Only used if 'Is Sqm Based' is checked. E.g., 5 means 100m² adds 500 minutes."))
    is_sqm_based = models.BooleanField(default=False, verbose_name=_("Is Sqm Based?"))
    price_per_sqm = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name=_("Price Per Sqm / Per Window"))
    is_window_service = models.BooleanField(default=False, verbose_name=_("Is Window Cleaning Service?"))
    is_variant_based = models.BooleanField(
        default=False,
        verbose_name=_("Is Variant Based?"),
        help_text=_("If checked, the calculator shows this service's variants (additional services linked via 'Parent service') instead of rooms/bathrooms; at least one variant must be chosen."),
    )
    order = models.PositiveIntegerField(_("Display Order"), default=0)
    is_active = models.BooleanField(default=True, verbose_name=_("Is Active"))

    @property
    def from_price(self):
        """Цена «от» для карточек: у вариант-услуги — минимальный активный
        вариант за штуку (base_price у неё нулевой). Ставка за м² не «от»:
        16 zł/m² не означает заказ за 16 zł. С prefetch_related('variants')
        работает из кэша, без запроса на каждую услугу."""
        if self.is_variant_based:
            active = [v for v in self.variants.all() if v.is_active]
            prices = [v.price for v in active if not v.is_sqm_based] or [v.price for v in active]
            if prices:
                return min(prices)
        return self.base_price

    def __str__(self): return self.name
    class Meta:
        verbose_name = _("Основная услуга")
        verbose_name_plural = _("Основные услуги")
        ordering = ['order']

class AdditionalService(models.Model):
    # ... (поля name, price, etc. остаются)
    name = models.CharField(max_length=100, verbose_name=_("Service Name"))
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Price"))
    
    # --- НОВОЕ ПОЛЕ ---
    price_description = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Price Description"),
        help_text=_("Ex: 'per item', 'per hour'. Leave empty if not needed.")
    )
    
    is_quantity_based = models.BooleanField(
        default=False,
        verbose_name=_("Is quantity-based?"),
        help_text=_("If checked, a quantity selector will be shown instead of a checkbox.")
    )

    # CASCADE, не SET_NULL: осиротевшие варианты не должны попадать в общий
    # список доп. услуг всех уборки — удаляем родителя вместе с его вариантами.
    parent_service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name='variants',
        null=True,
        blank=True,
        verbose_name=_("Parent service"),
        help_text=_("Leave empty for a global extra. Set to make this row a variant of that service: it is offered only when that service is selected."),
    )
    is_sqm_based = models.BooleanField(
        default=False,
        verbose_name=_("Is sqm-based?"),
        help_text=_("If checked, price is per m² and the picker shows a decimal area input instead of a quantity stepper."),
    )

    is_for_kitchen = models.BooleanField(_("For Kitchen Cleaning Page"), default=False, help_text=_("Check this if the service should be displayed on the Kitchen Cleaning page."))
    order = models.PositiveIntegerField(default=0, verbose_name=_("Display Order"), help_text=_("Services with a lower number will be displayed first."))
    is_active = models.BooleanField(default=True, verbose_name=_("Is Active"))
    duration_minutes = models.PositiveIntegerField(_("Duration (minutes)"), default=0, help_text=_("How many minutes does this service add to the total cleaning time?"))
    icon = models.ImageField(upload_to='service_icons/', blank=True, null=True, verbose_name=_("Icon"))

    def __str__(self): return self.name

    def save(self, *args, **kwargs) -> None:
        is_new = self._state.adding
        super().save(*args, **kwargs)
        # Иконка показывается 48px: 96px WebP достаточно и весит килобайты вместо сотен КБ
        if is_new and self.icon:
            new_path = to_webp(self.icon.path, max_size=96)
            if new_path != self.icon.path:
                self.icon = Path(new_path).relative_to(settings.MEDIA_ROOT).as_posix()
                super().save(update_fields=['icon'])
    class Meta:
        verbose_name = _("Дополнительная услуга")
        verbose_name_plural = _("Дополнительные услуги")
        ordering = ['order']

class KitchenCleaningFeature(models.Model):
    # ... (эта модель без изменений)
    CATEGORY_CHOICES = [('wash', _('Wash inside and out')), ('wipe', _('Wipe and clean')),]
    title = models.CharField(_("Title"), max_length=100)
    icon = models.FileField(_("Icon"), upload_to='kitchen_features_icons/')
    category = models.CharField(_("Category"), max_length=10, choices=CATEGORY_CHOICES, default='wash')
    order = models.PositiveIntegerField(_("Display Order"), default=0)
    def __str__(self): return self.title
    class Meta:
        verbose_name = _("Kitchen Cleaning Feature")
        verbose_name_plural = _("Kitchen Cleaning Features")
        ordering = ['category', 'order']

class ServiceFeature(models.Model):
    # ... (эта модель без изменений)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name='features', verbose_name=_("Service"))
    description = models.CharField(max_length=255, verbose_name=_("Description"))
    order = models.PositiveIntegerField(default=0, verbose_name=_("Order"))
    def __str__(self): return self.description
    class Meta:
        verbose_name = _("Service Feature")
        verbose_name_plural = _("Service Features")
        ordering = ['order']