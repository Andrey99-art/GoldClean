from django.db import migrations

DOMAIN = 'goldclean2026.pl'
NAME = 'Gold Clean'


def set_site(apps, schema_editor) -> None:
    """Домен сайта для sitemap/canonical: по умолчанию Django отдаёт example.com."""
    Site = apps.get_model('sites', 'Site')
    Site.objects.update_or_create(pk=1, defaults={'domain': DOMAIN, 'name': NAME})


def noop(apps, schema_editor) -> None:
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('sites', '0002_alter_domain_unique'),
        ('core', '0014_lead_lead_status_created_idx'),
    ]

    operations = [
        migrations.RunPython(set_site, noop),
    ]
