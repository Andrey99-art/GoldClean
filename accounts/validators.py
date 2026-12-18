# ПУТЬ: accounts/validators.py
# КОНТЕКСТ: владелец просил принимать в username настоящие имена — буквы
# (в т.ч. польские и кириллические), пробелы, дефисы и апострофы, без цифр.
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

# Обычный дефис и апостроф + типографские ’ (их ставит автозамена на телефонах)
_EXTRA_CHARS = " -'’"


class RealNameValidator:
    """Имя клиента: буквы Unicode + пробелы/дефисы/апострофы, без цифр."""

    message = _("Letters, spaces, hyphens and apostrophes — your real name.")
    code = "invalid_real_name"

    def __call__(self, value: str) -> None:
        if not value or not any(ch.isalpha() for ch in value):
            raise ValidationError(self.message, code=self.code)
        if any(not (ch.isalpha() or ch in _EXTRA_CHARS) for ch in value):
            raise ValidationError(self.message, code=self.code)


def apply_real_name_username_validator() -> None:
    """Подменяет стандартный ASCII-валидатор username на валидатор имён.

    Проект использует встроенную модель User (своего пользователя нет), а её
    валидатор режет пробелы/апострофы. Валидаторы поля — рантайм-объекты,
    в миграциях они не участвуют, поэтому меняем их на старте приложения.
    """
    field = User._meta.get_field('username')
    field.validators = [RealNameValidator()]
