# ПУТЬ: core/management/commands/create_staff_user.py
# КОНТЕКСТ: ограниченный аккаунт Анны в админке — всё для работы с лидами,
# заказами и ответами бота, без прав на пользователей и суперпользователя.
# Идемпотентен: повторный запуск обновляет права, пароль не трогает.

import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError

# Рабочий набор прав: карточки лидов и заказов (просмотр/статусы/заметки),
# ответы бота (полные), тексты сайта, каталог услуг и профиль клиента.
# Сознательно нет: users, настройки кода, удаление лидов/заказов.
STAFF_PERMISSIONS = {
    'core': ('view_lead', 'change_lead',
             'view_botfaq', 'add_botfaq', 'change_botfaq', 'delete_botfaq',
             'view_siteconfiguration', 'change_siteconfiguration'),
    'orders': ('view_order', 'change_order'),
    'products': ('view_service',),
    'accounts': ('view_profile',),
}


class Command(BaseCommand):
    help = 'Создаёт или обновляет ограниченный аккаунт менеджера (без прав на пользователей).'

    def add_arguments(self, parser) -> None:
        parser.add_argument('--username', default='',
                            help='Имя пользователя; если не задано — спросит интерактивно.')

    def handle(self, *args, **options) -> None:
        username = options['username'].strip()
        if not username:
            username = input('Имя пользователя: ').strip()
        if not username:
            raise CommandError('Имя пользователя не может быть пустым.')

        user_model = get_user_model()
        existing = user_model.objects.filter(username=username).first()

        password = ''
        if existing is None:
            for _ in range(3):
                candidate = getpass.getpass('Пароль: ')
                repeat = getpass.getpass('Ещё раз: ')
                if candidate and candidate == repeat:
                    password = candidate
                    break
                self.stderr.write('Пароли пустые или не совпали — попробуйте ещё раз.')
            if not password:
                raise CommandError('Не удалось ввести пароль.')

        user, _created = user_model.objects.get_or_create(
            username=username,
            defaults={'is_staff': True, 'is_active': True},
        )
        user.is_staff = True
        user.is_active = True
        # страховка: аккаунт менеджера никогда не получает суперпользователя
        user.is_superuser = False
        if password:
            user.set_password(password)
        user.save()

        wanted = []
        for app_label, codenames in STAFF_PERMISSIONS.items():
            wanted += list(Permission.objects.filter(
                content_type__app_label=app_label, codename__in=codenames))
        expected = sum(len(codenames) for codenames in STAFF_PERMISSIONS.values())
        if len(wanted) != expected:
            # опечатка в кодовом имени молча недодала бы прав — не молчим
            raise CommandError(
                f'Найдено {len(wanted)} прав из {expected} — проверьте STAFF_PERMISSIONS.')
        user.user_permissions.set(wanted)

        action = 'создан' if password else 'обновлены права (пароль не менялся)'
        self.stdout.write(self.style.SUCCESS(
            f'Аккаунт {username}: {action}. Прав: {len(wanted)}.'))
        self.stdout.write('Анна входит на панель и меняет пароль в разделе '
                          '«Мой профиль → Сменить пароль».')
