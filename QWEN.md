# Gold Clean Warszawa — cleaning_service

## Goal
Live multilingual (en/pl/ru/uk) website for a Warsaw cleaning service: service catalog,
price calculator, online ordering with Stripe, reviews, gallery, admin dashboards.
Current phase: deployed and actively adding features.

## Stack
- Python 3.11 (Docker image), Django 4.2.25, PostgreSQL 15
- django-modeltranslation, django-solo, django-apscheduler, stripe, google-api-python-client (Gmail), whitenoise, gunicorn
- Package manager: **pip + requirements.txt** (do not switch to uv — Docker build depends on it)
- Everything runs through Docker Compose (`web` + `db`); the in-repo `venv/` is a Windows leftover — ignore it

## Commands (run from repo root; stack must be up: `docker compose up -d`)
- Run server: `docker compose up -d` → http://localhost:8000
- Check: `docker compose exec web python manage.py check`
- Migrations pending?: `docker compose exec web python manage.py makemigrations --check --dry-run`
- Test: `docker compose exec web python manage.py test` (single app: `... test orders`)
- Translations: `docker compose exec web python manage.py makemessages -a` / `compilemessages`
- Lint/format: TODO(owner): no ruff/black configured in this repo

## Layout
- `config/`: settings.py (single file, env via python-dotenv), urls, wsgi/asgi
- `core/`: site pages, price calculator API, SiteConfiguration (solo), sitemaps, Gmail authorize command
- `orders/`: Order + City models, order flow, `orders/tests.py` (integration test of calculator→session→order)
- `products/`: Service, AdditionalService, KitchenCleaningFeature
- `accounts/`, `gallery/`, `reviews/`: auth/profiles, portfolio images, customer reviews
- `templates/`: root templates (base.html with SEO/OG/GTM head); `static/`: css/js/images
- `staticfiles/`: collectstatic output — generated, never edit
- `locale/{en,pl,ru,uk}/`: Django translations; model fields translated via `*/translation.py`
- `media/`: user uploads — never commit
- `Dockerfile`, `docker-compose.yml`, `entrypoint.sh`: deployment (gunicorn + whitenoise)

## Must-know rules
- Code comments and commit context are in Russian; site copy targets Polish customers.
- Never edit an applied migration; commit migrations together with the model change.
- Money is Decimal(10,2); never float. `USE_TZ` → `timezone.now()` only.
- Secrets live in `.env` (denied to tools) — never hardcode, never read aloud.
- Never make live Stripe calls or send real email (Gmail/SMTP); test mode/console only, with approval.
- Never touch the production server (217.154.149.215 / goldclean2026.pl) or its DB; deploys are done by the owner from prepared commands.
- The owner also edits code directly on the server (`/root/goldclean`, pushes via PAT to GoldClean.git): before trusting local state, ask whether the server has newer changes; sync = server commit+push, then local stash → pull → pop.
- Git: work directly on `main`, commit accepted steps, **never push automatically**.
- Visual/UI changes are verified by the owner in a real browser before committing — always name the URLs to check.
- One experience per surface: when a preview route is superseded by the real integration, alias it (302) in the same commit — never leave both live.

## Agents (`.qwen/agents/`)
- `backend-dev`: Django models/views/forms/pricing/migrations/tests in the apps
- `frontend-ui`: templates, static CSS/JS, SEO blocks
- `devops`: Dockerfile, docker-compose, entrypoint — prepares deploy commands, never deploys
- `content-i18n`: .po files (en/pl/ru/uk), makemessages/compilemessages, translation.py

## Workflow
- Start each session with `/ak:start`; before leaving, run `/ak:handoff`.
- Engineering style comes from the `ak:engineering` skill; do not restate it here.
- Path-gated rule skills in `.qwen/skills/` (models, views, templates, tests, i18n) load automatically when matching files are touched.
