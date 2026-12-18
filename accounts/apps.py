# accounts/apps.py
from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
    verbose_name = "Пользователи"

    def ready(self) -> None:
        # Импорт внутри ready: модели к этому моменту гарантированно загружены.
        from .validators import apply_real_name_username_validator
        apply_real_name_username_validator()
