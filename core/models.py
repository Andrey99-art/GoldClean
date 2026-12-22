# File: core/models.py

import secrets
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils import timezone
from solo.models import SingletonModel

from .image_pipeline import to_webp

class CleaningArea(models.Model):
    title = models.CharField(_("Title"), max_length=100, help_text=_("e.g., 'Bathroom', 'Kitchen'"))
    image = models.ImageField(_("Image"), upload_to='cleaning_areas/')
    order = models.PositiveIntegerField(_("Display Order"), default=0, help_text=_("Lower numbers are displayed first."))

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs) -> None:
        is_new = self._state.adding
        super().save(*args, **kwargs)
        # Только при создании: пережатие при каждом save теряет качество (см. GalleryImage)
        if is_new and self.image:
            new_path = to_webp(self.image.path)
            if new_path != self.image.path:
                self.image = Path(new_path).relative_to(settings.MEDIA_ROOT).as_posix()
                super().save(update_fields=['image'])

    class Meta:
        verbose_name = _("Cleaning Area")
        verbose_name_plural = _("Cleaning Areas")
        ordering = ['order']


class FeaturePoint(models.Model):
    area = models.ForeignKey(
        CleaningArea, 
        on_delete=models.CASCADE, 
        related_name='feature_points', 
        verbose_name=_("Cleaning Area")
    )
    description = models.CharField(_("Description"), max_length=200)
    position_x = models.FloatField(
        _("Position X (%)"), 
        default=50.0, 
        help_text=_("Horizontal position from left to right, in percent (e.g., 25.5)")
    )
    position_y = models.FloatField(
        _("Position Y (%)"), 
        default=50.0, 
        help_text=_("Vertical position from top to bottom, in percent (e.g., 70)")
    )

    def __str__(self):
        return self.description


class SiteConfiguration(SingletonModel):
    cancellation_fee = models.DecimalField(
        _("Cancellation Fee (zł)"),
        max_digits=10,
        decimal_places=2,
        default=50.00,
        help_text=_("The fee charged for cancellations made less than 24 hours in advance.")
    )
    animals_surcharge = models.DecimalField(
        _("Animals surcharge (zł)"),
        max_digits=10,
        decimal_places=2,
        default=30.00,
        help_text=_("Added once per order when the client marks that there are animals at home.")
    )
    services_page_enabled = models.BooleanField(
        _("Показывать страницу 'Услуги'"),
        default=True,
        help_text=_("Если флаг выключен, ссылка на страницу 'Услуги' исчезнет из навигации сайта.")
    )
    telegram_link = models.URLField(
        _("Telegram Link"),
        max_length=255, 
        blank=True,     
        null=True, 
        help_text=_("Full URL to the Telegram account, e.g., https://t.me/your_account")
    )
    whatsapp_link = models.URLField(
       _("WhatsApp Link"),
       max_length=255,
       blank=True,
       null=True,
       help_text=_("Full URL to WhatsApp, e.g., https://wa.me/48781628269")
    )
    
    instagram_link = models.URLField(
        _("Instagram Link"),
        max_length=255,
        blank=True,
        null=True,
        help_text=_("Full URL to Instagram, e.g., https://www.instagram.com/your_account")
    )
    
    # === СКИДКИ ===
    new_client_discount_enabled = models.BooleanField(
        _("Скидка для новых клиентов"),
        default=False,
        help_text=_("Включить скидку для первого заказа новых клиентов")
    )
    new_client_discount_percent = models.PositiveIntegerField(
        _("Скидка нового клиента (%)"),
        default=25,
        help_text=_("Размер скидки для первого заказа в процентах")
    )
    subscription_discount_enabled = models.BooleanField(
        _("Скидки по подписке"),
        default=True,
        help_text=_("Включить скидки за регулярную уборку")
    )
    discount_weekly = models.PositiveIntegerField(
        _("Скидка: еженедельно (%)"),
        default=20,
        help_text=_("Скидка за еженедельную уборку")
    )
    discount_bi_weekly = models.PositiveIntegerField(
        _("Скидка: раз в 2 недели (%)"),
        default=15,
        help_text=_("Скидка за уборку раз в две недели")
    )
    discount_monthly = models.PositiveIntegerField(
        _("Скидка: ежемесячно (%)"),
        default=10,
        help_text=_("Скидка за ежемесячную уборку")
    )
    max_combined_discount = models.PositiveIntegerField(
        _("Макс. комбинированная скидка (%)"),
        default=30,
        help_text=_("Максимальная скидка при комбинации нескольких типов")
    )

    is_new_year_theme = models.BooleanField(
        _("Новогоднее оформление"),
        default=False,
        help_text=_("Включить падающий снег и новогоднюю шапку на логотипе")
    )

    # === TELEGRAM-БОТ ЛИДОВ ===
    # Тексты меняет владелец в админке без правки кода; {name} подставляет имя лида.
    tg_greeting_pl = models.TextField(
        _("Telegram: приветствие (PL)"),
        default="Dzień dobry, {name}! Tu Gold Clean — profesjonalne sprzątanie w Warszawie. "
                "Otrzymaliśmy Twoje zgłoszenie. Doprecyzuj, proszę, zakres usługi — "
                "wybierz poniżej, a przygotujemy dokładną wycenę.",
        help_text=_("Первое сообщение бота лиду на польском. Плейсхолдер {name} = имя лида."),
    )
    tg_greeting_en = models.TextField(
        _("Telegram: приветствие (EN)"),
        default="Good afternoon, {name}! This is Gold Clean — professional cleaning in Warsaw. "
                "We have received your request. Please tell us what you need cleaned — "
                "choose below and we will prepare an exact quote.",
    )
    tg_greeting_ru = models.TextField(
        _("Telegram: приветствие (RU)"),
        default="Добрый день, {name}! Это Gold Clean — профессиональная уборка в Варшаве. "
                "Мы получили вашу заявку. Уточните, пожалуйста, что именно нужно убрать — "
                "выберите услугу ниже, и мы подготовим точную цену.",
    )
    tg_greeting_uk = models.TextField(
        _("Telegram: приветствие (UK)"),
        default="Добрий день, {name}! Це Gold Clean — професійне прибирання у Варшаві. "
                "Ми отримали вашу заявку. Уточніть, будь ласка, що саме потрібно прибрати — "
                "оберіть послугу нижче, і ми підготуємо точну ціну.",
    )
    tg_autoreply_pl = models.TextField(
        _("Telegram: автоответ (PL)"),
        default="Dziękujemy za wiadomość! Najszybciej pomożemy przez przyciski poniżej "
                "lub telefonicznie: +48 781 628 269. Możesz też od razu obliczyć cenę "
                "w kalkulatorze na naszej stronie.",
        help_text=_("Ответ на нераспознанный текст лида на польском."),
    )
    tg_autoreply_en = models.TextField(
        _("Telegram: автоответ (EN)"),
        default="Thank you for your message! The fastest way is to use the buttons below "
                "or call us: +48 781 628 269. You can also calculate the price right away "
                "on our website.",
    )
    tg_autoreply_ru = models.TextField(
        _("Telegram: автоответ (RU)"),
        default="Спасибо за сообщение! Быстрее всего поможем через кнопки ниже или по телефону: "
                "+48 781 628 269. Вы также можете сразу рассчитать цену в калькуляторе на нашем сайте.",
    )
    tg_autoreply_uk = models.TextField(
        _("Telegram: автоответ (UK)"),
        default="Дякуємо за повідомлення! Найшвидше допоможемо через кнопки нижче або за телефоном: "
                "+48 781 628 269. Ви також можете одразу розрахувати ціну в калькуляторі на нашому сайті.",
    )

    def __str__(self):
        return str(_("Site Configuration"))

    class Meta:
        verbose_name = _("Site Configuration")


class PromoBanner(models.Model):
    """Промо-баннер для праздников и акций"""
    
    CONTENT_TYPE_CHOICES = [
        ('image', _('Image (PNG, JPG, GIF)')),
        ('video', _('Video (MP4, WebM)')),
        ('lottie', _('Lottie Animation (JSON)')),
        ('text_only', _('Text Only')),
    ]
    
    # Основные поля
    name = models.CharField(
        _("Banner Name"),
        max_length=100,
        help_text=_("Internal name for admin, e.g., 'New Year 2026'")
    )
    content_type = models.CharField(
        _("Content Type"),
        max_length=20,
        choices=CONTENT_TYPE_CHOICES,
        default='image'
    )
    
    # Медиа контент
    image = models.ImageField(
        _("Image / GIF"),
        upload_to='promo_banners/',
        blank=True,
        null=True,
        help_text=_("Upload image or animated GIF")
    )
    video_file = models.FileField(
        _("Video File"),
        upload_to='promo_banners/videos/',
        blank=True,
        null=True,
        help_text=_("Upload MP4 or WebM video")
    )
    lottie_json = models.FileField(
        _("Lottie Animation"),
        upload_to='promo_banners/lottie/',
        blank=True,
        null=True,
        help_text=_("Upload Lottie JSON file")
    )
    
    # Текстовый контент
    title = models.CharField(
        _("Title"),
        max_length=200,
        blank=True,
        help_text=_("Holiday greeting or promo title")
    )
    description = models.TextField(
        _("Description"),
        blank=True,
        help_text=_("Additional text or message")
    )
    
    # Ссылка
    link = models.URLField(
        _("Link URL"),
        blank=True,
        null=True,
        help_text=_("Optional: URL to open when banner is clicked")
    )
    link_text = models.CharField(
        _("Link Button Text"),
        max_length=50,
        blank=True,
        default="",
        help_text=_("Text for the button, e.g., 'Learn more'")
    )
    
    # Период показа
    start_date = models.DateTimeField(
        _("Start Date"),
        blank=True,
        null=True,
        help_text=_("When to start showing the banner. Leave empty to show immediately.")
    )
    end_date = models.DateTimeField(
        _("End Date"),
        blank=True,
        null=True,
        help_text=_("When to stop showing the banner. Leave empty to show indefinitely.")
    )
    
    # Настройки отображения
    is_active = models.BooleanField(
        _("Active"),
        default=True,
        help_text=_("Enable or disable this banner")
    )
    show_border = models.BooleanField(
        _("Show Border"),
        default=True,
        help_text=_("Show decorative border around the banner")
    )
    border_style = models.CharField(
        _("Border Style"),
        max_length=20,
        choices=[
            ('gold', _('Gold (default)')),
            ('festive', _('Festive (animated)')),
            ('minimal', _('Minimal')),
            ('none', _('No border')),
        ],
        default='gold'
    )
    background_color = models.CharField(
        _("Background Color"),
        max_length=20,
        blank=True,
        default='',
        help_text=_("CSS color, e.g., '#ffffff' or 'transparent'")
    )
    
    # Приоритет (если несколько баннеров активны)
    priority = models.PositiveIntegerField(
        _("Priority"),
        default=0,
        help_text=_("Higher number = higher priority. Banner with highest priority will be shown.")
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Promo Banner")
        verbose_name_plural = _("Promo Banners")
        ordering = ['-priority', '-created_at']

    def __str__(self):
        return self.name

    def is_visible(self):
        """Проверяет, должен ли баннер отображаться сейчас"""
        if not self.is_active:
            return False
        
        now = timezone.now()
        
        if self.start_date and now < self.start_date:
            return False
        
        if self.end_date and now > self.end_date:
            return False
        
        return True
    
    is_visible.boolean = True
    is_visible.short_description = _("Currently Visible")


class BotFaq(models.Model):
    """Вопрос-ответ бота: триггеры Анны главнее встроенных намерений.
    Ответы она правит сама в админке, без кода."""

    name = models.CharField(
        _('Название (для админки)'),
        max_length=100,
        help_text='Например: «Что входит в уборку»',
    )
    patterns = models.CharField(
        _('Триггеры'),
        max_length=255,
        help_text='Слова или фразы через запятую, регистр не важен. '
                  'Совпадение проверяется по вхождению в сообщение лида.',
    )
    answer_pl = models.TextField(_('Ответ (PL)'), help_text='Ответ лида на польском.')
    answer_en = models.TextField(_('Ответ (EN)'), blank=True, help_text='Пусто → польский.')
    answer_ru = models.TextField(_('Ответ (RU)'), blank=True, help_text='Пусто → польский.')
    answer_uk = models.TextField(_('Ответ (UK)'), blank=True, help_text='Пусто → польский.')
    is_active = models.BooleanField(_('Активен'), default=True)
    order = models.PositiveIntegerField(
        _('Приоритет'),
        default=0,
        help_text='Меньше число — проверяется раньше.',
    )

    class Meta:
        verbose_name = _('Telegram-бот: вопрос-ответ')
        verbose_name_plural = _('Telegram-бот: вопросы-ответы')
        ordering = ['order', 'pk']

    def __str__(self) -> str:
        return self.name


def _generate_tg_token() -> str:
    """Токен deep-link t.me/<bot>?start=<token>: 22 символа urlsafe,
    влезает в лимит start-параметра Telegram (64)."""
    return secrets.token_urlsafe(16)


class Lead(models.Model):
    """
    Модель для хранения заявок с pop-up формы.
    """
    STATUS_CHOICES = [
        ('new', _('New')),
        ('contacted', _('Contacted')),
        ('converted', _('Converted to Order')),
        ('cancelled', _('Cancelled')),
    ]
    
    name = models.CharField(_('Name'), max_length=100)
    phone = models.CharField(_('Phone'), max_length=20)
    email = models.EmailField(_('Email'))
    message = models.TextField(_('Message'), blank=True)
    
    status = models.CharField(
        _('Status'),
        max_length=20,
        choices=STATUS_CHOICES,
        default='new'
    )
    
    created_at = models.DateTimeField(_('Created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated at'), auto_now=True)
    ip_address = models.GenericIPAddressField(_('IP Address'), blank=True, null=True)
    user_agent = models.TextField(_('User Agent'), blank=True)
    
    converted_user = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='leads',
        verbose_name=_('Converted User')
    )
    
    admin_notes = models.TextField(_('Admin Notes'), blank=True)
    
    # === Поля из Google Sheets (Instagram Lead Ads) ===
    SOURCE_CHOICES = [
        ('website', _('Website')),
        ('instagram', _('Instagram')),
        ('facebook', _('Facebook')),
        ('bot', _('Telegram bot (open door)')),
        ('other', _('Other')),
    ]
    
    PROCESSING_STATUS_CHOICES = [
        ('not_processed', _('Not Processed')),
        ('processed', _('Processed')),
    ]
    
    ORDER_STATUS_CHOICES = [
        ('not_ordered', _('Not Ordered')),
        ('in_progress', _('In Progress')),
        ('ordered', _('Ordered')),
    ]
    
    service_name = models.CharField(_('Service'), max_length=255, blank=True)
    source = models.CharField(_('Source'), max_length=50, choices=SOURCE_CHOICES, default='website')
    platform = models.CharField(_('Platform'), max_length=50, blank=True, help_text='fb / ig')
    audience = models.CharField(_('Audience'), max_length=100, blank=True)
    campaign = models.CharField(_('Campaign'), max_length=255, blank=True)
    ad_group = models.CharField(_('Ad Group'), max_length=255, blank=True)
    utm_source = models.CharField(_('UTM Source'), max_length=255, blank=True, default='')
    utm_medium = models.CharField(_('UTM Medium'), max_length=255, blank=True, default='')
    utm_campaign = models.CharField(_('UTM Campaign'), max_length=255, blank=True, default='')
    utm_term = models.CharField(_('UTM Term'), max_length=255, blank=True, default='')
    utm_content = models.CharField(_('UTM Content'), max_length=255, blank=True, default='')
    gclid = models.CharField(_('Google Click ID'), max_length=255, blank=True, default='')
    processing_time = models.CharField(_('Processing Time'), max_length=50, blank=True)
    processing_status = models.CharField(_('Processing Status'), max_length=20, choices=PROCESSING_STATUS_CHOICES, default='not_processed')
    order_status = models.CharField(_('Order Status'), max_length=20, choices=ORDER_STATUS_CHOICES, default='not_ordered')
    order_amount = models.DecimalField(_('Order Amount'), max_digits=10, decimal_places=2, null=True, blank=True)
    lead_received_at = models.DateTimeField(_('Lead Received At'), null=True, blank=True, help_text='Время поступления из Google Sheets')
    sheets_row_id = models.PositiveIntegerField(_('Sheets Row ID'), null=True, blank=True, unique=True, help_text='Номер строки в Google Sheets для предотвращения дублей')
    sheets_content_hash = models.CharField(
        _('Sheets Content Hash'),
        max_length=64,
        null=True,
        blank=True,
        unique=True,
        help_text='SHA-1 от «имя|телефон|email|время|услуга»: тот же лид на другой строке листа не создаётся',
    )

    # === TELEGRAM-БОТ ЛИДОВ (opt-in через deep-link) ===
    # null=True у tg_token: старые строки до backfill-миграции не имеют токена
    language = models.CharField(
        _('Language'),
        max_length=7,
        default='pl',
        help_text='Язык страницы, с которой пришёл лид; бот отвечает на нём',
    )
    tg_token = models.CharField(
        _('Telegram token'),
        max_length=32,
        unique=True,
        blank=True,
        null=True,
        default=_generate_tg_token,
        help_text='Случайный токен deep-link, выдаётся при создании лида',
    )
    tg_chat_id = models.BigIntegerField(
        _('Telegram chat id'),
        null=True,
        blank=True,
        help_text='Чат лида в Telegram после нажатия Start',
    )
    tg_opted_in_at = models.DateTimeField(
        _('Telegram opt-in at'),
        null=True,
        blank=True,
        help_text='Момент, когда лид открыл бота',
    )
    tg_choices = models.JSONField(
        _('Telegram choices'),
        default=dict,
        blank=True,
        help_text='Ответы воронки: услуга, частота, предпочтение связи',
    )
    tg_state = models.CharField(
        _('Telegram funnel state'),
        max_length=20,
        blank=True,
        default='',
        help_text='Шаг воронки или done/blocked',
    )

    class Meta:
        verbose_name = _('Lead')
        verbose_name_plural = _('Leads')
        ordering = ['-created_at']
        # Синхронизация и админка фильтруют лиды по статусу и дате
        indexes = [
            models.Index(fields=['status', '-created_at'], name='lead_status_created_idx'),
        ]
    
    def __str__(self):
        return f"{self.name} - {self.phone} ({self.get_status_display()})"