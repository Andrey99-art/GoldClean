---
name: i18n
description: Conventions for translations in this repo — locale .po files and django-modeltranslation. Applies when editing locale files or translation.py.
paths:
  - "locale/**"
  - "**/translation.py"
---

# i18n — repo conventions

- Four locales: `en`, `pl`, `ru`, `uk` (`locale/<lang>/LC_MESSAGES/django.po`). Russian is the working source language of the codebase comments; site copy targets Polish customers.
- Two translation layers:
  1. Code/template strings — `{% trans %}` / `_()` → extracted with `makemessages -a`, compiled with `compilemessages` (run both inside Docker; gettext is installed in the image).
  2. Model fields — `django-modeltranslation`: fields registered in each app's `translation.py` get `_en/_pl/_ru/_uk` DB columns; content is edited in Django admin, not in code.
- Never translate placeholders (`%s`, `%(name)s`, `{}`), HTML tags, or `{% ... %}` markers inside msgids; keep them byte-identical.
- Never hand-invent msgids — they must come from `makemessages`.
- Fuzzy entries must be resolved before a release; report fuzzy/untranslated counts per locale after a translation pass.
- Adding a translatable model field: model change + `translation.py` registration + migration (the `_xx` columns) in one commit.
