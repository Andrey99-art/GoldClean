from django.db import migrations

# Стартовые вопросы-ответы: каждый факт взят из моделей (cancellation_fee,
# скидки SiteConfiguration, PAYMENT_CHOICES, is_window_service, City.delivery_charge).
# Анна правит тексты в админке; при смене значений в настройках стоит
# обновить и текст ответов.

SEEDS = [
    {
        'name': 'Отмена уборки',
        'patterns': 'anulowac, anulowanie, anuluję, cancel, odwoła, odwołam, '
                    'отмен, скасув, скасую',
        'answer_pl': 'Anulowanie mniej niż 24 godziny przed terminem wiąże się '
                     'z opłatą 50 zł. Wcześniej — bez opłat. Prosimy dać znać '
                     'jak najszybciej.',
        'answer_en': 'Cancelling less than 24 hours before the appointment '
                     'carries a 50 zł fee. Earlier cancellations are free. '
                     'Please let us know as soon as possible.',
        'answer_ru': 'Отмена менее чем за 24 часа до уборки — сбор 50 zł. '
                     'Раньше — бесплатно. Сообщите нам, пожалуйста, '
                     'как можно раньше.',
        'answer_uk': 'Скасування менш ніж за 24 години до прибирання — збір '
                     '50 zł. Раніше — безкоштовно. Повідомте нас, будь ласка, '
                     'якнайшвидше.',
        'order': 10,
    },
    {
        'name': 'Скидки',
        'patterns': 'rabat, rabaty, zniżk, znizk, promocj, discount, '
                    'скидк, знижк',
        'answer_pl': 'Regularne sprzątanie jest tańsze: co tydzień −20%, '
                     'co 2 tygodnie −15%, raz w miesiącu −10%. Nowym klientom '
                     'możemy zaoferować rabat na pierwsze sprzątanie — '
                     'zadzwoń: +48 781 628 269.',
        'answer_en': 'Regular cleaning is cheaper: weekly −20%, every 2 weeks '
                     '−15%, monthly −10%. New clients can get a first-cleaning '
                     'discount — call us: +48 781 628 269.',
        'answer_ru': 'Регулярная уборка дешевле: каждую неделю −20%, раз в '
                     '2 недели −15%, раз в месяц −10%. Новым клиентам — '
                     'скидка на первую уборку, уточните по телефону '
                     '+48 781 628 269.',
        'answer_uk': 'Регулярне прибирання дешевше: щотижня −20%, раз на '
                     '2 тижні −15%, раз на місяць −10%. Новим клієнтам — '
                     'знижка на перше прибирання, уточніть за телефоном '
                     '+48 781 628 269.',
        'order': 20,
    },
    {
        'name': 'Оплата',
        'patterns': 'płatnoś, platnoś, płatność, payment, gotówk, cash, '
                    'оплат, оплатить, сплат',
        'answer_pl': 'Można zapłacić gotówką po sprzątaniu albo kartą online '
                     'przy zamówieniu — wybierz w kalkulatorze.',
        'answer_en': 'You can pay in cash after the cleaning or by card online '
                     'when ordering — choose in the calculator.',
        'answer_ru': 'Можно оплатить наличными после уборки или картой онлайн '
                     'при заказе — выберите в калькуляторе.',
        'answer_uk': 'Можна сплатити готівкою після прибирання або карткою '
                     'онлайн при замовленні — оберіть у калькуляторі.',
        'order': 30,
    },
    {
        'name': 'Мойка окон',
        'patterns': 'okna, okien, окна, вікна, windows',
        'answer_pl': 'Mycie okien to osobna usługa — w kalkulatorze wybierz '
                     'usługę mycia okien i podaj liczbę okien.',
        'answer_en': 'Window cleaning is a separate service — pick the window '
                     'service in the calculator and set the number of windows.',
        'answer_ru': 'Мойка окон — отдельная услуга: выберите её в калькуляторе '
                     'и укажите количество окон.',
        'answer_uk': 'Миття вікон — окрема послуга: оберіть її в калькуляторі '
                     'та вкажіть кількість вікон.',
        'order': 40,
    },
    {
        'name': 'Где убираем',
        'patterns': 'warszawa, warszawy, варшав, район, dzielnic, area, '
                    'окрест, околиц',
        'answer_pl': 'Sprzątamy całą Warszawę — koszt dojazdu zależy od miasta, '
                     'które wybierzesz w kalkulatorze.',
        'answer_en': 'We clean all of Warsaw — the travel cost depends on the '
                     'city you pick in the calculator.',
        'answer_ru': 'Убираем всю Варшаву — стоимость выезда зависит от города, '
                     'выбранного в калькуляторе.',
        'answer_uk': 'Прибираємо всю Варшаву — вартість виїзду залежить від '
                     'міста, обраного в калькуляторі.',
        'order': 50,
    },
]


def seed_faqs(apps, schema_editor) -> None:
    """Идемпотентно: get_or_create по названию, повторный запуск безопасен."""
    BotFaq = apps.get_model('core', 'BotFaq')
    for seed in SEEDS:
        BotFaq.objects.get_or_create(name=seed['name'], defaults=seed)


def noop(apps, schema_editor) -> None:
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0019_botfaq'),
    ]

    operations = [
        migrations.RunPython(seed_faqs, noop),
    ]
