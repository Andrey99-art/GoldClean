from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .validators import RealNameValidator


class RegistrationForm(UserCreationForm):
    # Имя клиента: настоящие имена с пробелами/дефисами/апострофами, без цифр.
    username = forms.CharField(
        max_length=150,
        required=True,
        label=_("Username"),
        help_text=_("Letters, spaces, hyphens and apostrophes — your real name."),
        validators=[RealNameValidator()],
        widget=forms.TextInput(attrs={'autocomplete': 'username', 'class': 'form-control'}),
    )

    # Добавляем кастомное поле email (у User оно есть, но не unique)
    email = forms.EmailField(
        required=True,
        label=_("Email"),
        widget=forms.EmailInput(attrs={'autocomplete': 'email', 'class': 'form-control'})
    )

    class Meta(UserCreationForm.Meta):
        # Стандартные поля ('username') + наше поле 'email'
        fields = UserCreationForm.Meta.fields + ('email',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control'})

    def clean_username(self) -> str:
        # Схлопываем лишние пробелы: «Анна   Ковальская » -> «Анна Ковальская»
        username = ' '.join((self.cleaned_data.get('username') or '').split())
        # Имя уникально без учёта регистра: «Anna» и «ANNA» — один клиент
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError(_("This name is already taken."))
        self.cleaned_data['username'] = username
        return username

    def clean_email(self) -> str:
        # Один email = один клиент. Проверка на уровне формы: в БД уже есть
        # исторические дубли, уникальный индекс без чистки данных не поставить.
        email = self.cleaned_data.get('email', '')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("This email is already registered."))
        return email


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    """Вход по имени пользователя ИЛИ по email (регистр email не важен)."""

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields['username'].label = _("Username or email")

    def clean(self) -> dict:
        username = self.cleaned_data.get('username', '')
        if '@' in username:
            user = User.objects.filter(email__iexact=username).order_by('pk').first()
            if user:
                self.cleaned_data['username'] = user.username
        return super().clean()
