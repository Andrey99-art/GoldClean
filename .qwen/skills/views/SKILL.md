---
name: views
description: Conventions for Django views, URLs and forms in this repo. Applies when editing views.py, urls.py or forms.py.
paths:
  - "**/views.py"
  - "**/views/*.py"
  - "**/urls.py"
  - "**/forms.py"
---

# Views, URLs & forms — repo conventions

- Function-based views with `render` / `redirect` / `get_object_or_404`; JSON endpoints return `JsonResponse` and are guarded with `@require_POST` (+ `@csrf_protect` where used).
- URLs: always `reverse('<name>')` / `{% url %}`, never hardcoded paths. Language-prefixed routing is handled by the project's URL config — keep new routes inside it.
- Price calculation lives in `core` (calculator API + session); order creation reads the saved session state. Don't duplicate pricing logic in templates or JS.
- Forms: Django forms with `gettext_lazy` labels; validation in the form (`clean_*`), not in the view.
- Mail: `django.core.mail` + `render_to_string` with templates from `templates/emails/`; real sending is configured via Gmail API (`core/management/commands/authorize_gmail.py`) — never trigger real sends from new code without the user's approval.
- Use `select_related` / `prefetch_related` in list views (admin dashboards, gallery, reviews).
- Logging via the `logging` module; no bare `print` in views.
- Several dependent writes (order + payment record): wrap in `transaction.atomic()`.

## Check after changes
- `docker compose exec web python manage.py check`
- `docker compose exec web python manage.py test <changed-apps>`
