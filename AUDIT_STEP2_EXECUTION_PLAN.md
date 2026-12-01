# Gold Clean — Audit Step 2: Execution Plan for deepseek-v4.1

Prepared 2026-12-01 from a full re-read of the code at HEAD `bc867a5` (main, clean tree,
6 commits ahead of `origin/main` = `cabbfd3`). This document is **self-contained**: you
(deepseek-v4.1) are the coding model. The owner pastes this file and approves each work
package. Do the work packages in order, one commit per package, never push.

Repo root (all paths below are relative to it):
`/home/andreyanatolevich/Gold_Clean/Gold_Clean_Warszawa/cleaning_service`

---

## 1. Mission

Fix the remaining security, SEO and performance findings of `AUDIT_PLAN.md` (step 1 is
already committed — see §3), plus the NEW findings discovered on 2026-12-01 (§4).
Every change must be verified by execution before its commit. Visual/SEO results are
gated by the owner in a real browser. Production is never touched by you.

## 2. Hard rules (non-negotiable)

1. **Stack:** Django 4.2.25, Python 3.11, PostgreSQL 15, Docker Compose (`web` + `db`),
   pip + `requirements.txt` (do NOT switch to uv). Everything runs through compose.
2. **Local ports:** `gym_app` occupies 8000/5432 on this machine. Use the override file
   `.qwen/tmp/compose.local-ports.yml` (web → **8001**, db → 5433). All compose commands
   below already include it. Local site: `http://localhost:8001/pl/`.
3. **Secrets:** `.env` is denied to your tools — never read it, never print it, never
   hardcode secrets. New env vars are given to the OWNER as lines to add (§8).
4. **Never:** live Stripe calls, real Gmail/SMTP sends, anything on the production server
   (`217.154.149.215` / `goldclean2026.pl`) or its DB. Deploys are owner-run (§9).
5. **Git:** work on `main`, `git add <explicit paths>` (never `-A`/`.`), commit accepted
   steps, **never push**. Commit messages: one line, Russian, `<scope>: <что сделано>`.
6. **Code comments/docstrings:** Russian, explain WHY only. Follow existing file style.
7. **Money:** `Decimal(10,2)` everywhere; never float for money math. `USE_TZ` →
   `timezone.now()` only.
8. **Migrations:** never edit an applied migration. New model change ⇒
   `makemigrations` in the same commit. Verify with
   `makemigrations --check --dry-run` (must report "No changes detected").
9. **Tests:** always `--noinput` (non-TTY hangs on the leftover-test-DB prompt otherwise).
   The repo has ONE real test (`orders/tests.py`, calculator→session→order flow) — keep it
   green and add the tests specified per package.
10. **Micro-steps:** one work package at a time; after each, show the decisive verification
    output and wait for the owner before the next. Do not refactor working code beyond
    what a package specifies. Park out-of-scope ideas as `📌 parking_lot:` lines.
11. **Server-sync rule:** the owner also edits code directly on the server. Before the
    final push (§9), ASK the owner whether the server has newer unpushed changes.
12. **Image assets:** the owner generates new images himself (Qwen Image). You only
    reference paths and check dimensions/weight via metadata (`ls`, `file`, Pillow) —
    never open image bytes with a vision tool. Conversions of EXISTING assets with
    Pillow are allowed (§ WP7).

## 3. Already done in step 1 (commit bd89544) — DO NOT REDO

- Telegram token/chat-ids read from env (`settings.py`); old token revoked by owner is
  still PENDING (§8 precondition P1).
- `EMAIL_BACKEND` = console when `DEBUG`, SMTP only in prod.
- `VACUUM_CLEANER_PRICE = Decimal('28.00')`.
- `/llms.txt` + `/llms-full.txt` routes exist (`config/urls.py`); templates present.
- robots.txt deduplicated: live source = `templates/robots.txt`; `static/robots.txt` and
  `static/sitemap.xml` are DELETED (verified 2026-12-01).
- Branded `templates/404.html` / `500.html` exist.
- Admin dashboard `except Exception` now calls `logger.exception`.
- `data_dump.json` untracked + ignored. CRLF phantoms fixed via `core.autocrlf=input`.
- Duplicate `whatsapp_link` AddField removed from migration history (84bdbbe).

Also verified during this study (close these audit items, no code needed):
- **E8 canonical:** `base.html` canonical = domain + `request.path` (query string already
  excluded); no paginated list views exist (reviews render in full on index). CLOSED.
- **P8 scheduler:** no `BackgroundScheduler`/`add_job` anywhere in repo code.
  `django-apscheduler` is installed but unused; `sync_leads` is a management command
  (`core/management/commands/sync_leads.py`) run by server cron. No 3× job risk. CLOSED
  (leave the installed app alone).
- **S8 signature:** `stripe_webhook` already verifies via `construct_event` and returns
  400 on bad payload/signature. Only idempotency is missing → WP4.
- **E9 banner:** a cookie banner ALREADY exists in `base.html` (accept/decline →
  `localStorage.cookieConsent`). The bug is that GTM fires regardless → WP10.

## 4. NEW findings (2026-12-01, verified in code) — folded into packages below

| # | Finding | Evidence |
|---|---------|----------|
| N1 | `order_success` leaks the newest order's id+price to ANY visitor: for anonymous users it falls back to `Order.objects.order_by('-created_at').first()` and renders pk/total_price into `dataLayer` | `orders/views.py::order_success`, `templates/orders/order_success.html` |
| N2 | `create_checkout_session(request, order_id)` has NO ownership/session check — anyone can create a Stripe session for any order id (enumeration + paying/probing foreign orders) | `orders/views.py::create_checkout_session` |
| N3 | HTML injection into admin email: `name/phone/email/message` interpolated raw into `html_content` in `submit_lead_form` | `core/views.py::submit_lead_form` |
| N4 | Telegram HTML injection: `notify_website_lead` / `notify_new_order` build `parse_mode='HTML'` messages from raw user input (name, phone, message, comments) | `core/telegram.py` |
| N5 | Calculator accepts negative/huge numbers: `sqm = int(data.get('sqm') or 0)` — negative sqm yields a NEGATIVE price; rooms/bathrooms/quantity unbounded | `core/views.py::calculate_price`, `calculate_window_price` |
| N6 | Lead form: no server-side email validation, no length caps, `print()` instead of logger, `except Exception: pass` around `Lead.objects.create` (leads silently lost) | `core/views.py::submit_lead_form` |
| N7 | Swallowed errors: bare `except: pass` around `use_new_client_discount()` and `except Exception: pass` around Telegram notify in `order_create`; bare `except:` in `calculate_price` profile check and `promo_banner` context processor | `orders/views.py`, `core/views.py`, `core/context_processors.py` |
| N8 | Admin dashboard queries statuses that do not exist: `status='pending'` and `status__in=['completed','confirmed']` — `Order.STATUS_CHOICES` = new/in_progress/completed/canceled ⇒ `pending_orders` always 0, revenue wrong | `config/urls.py::custom_admin_index` vs `orders/models.py` |
| N9 | robots.txt `Disallow: /order/`, `/accounts/` etc. do NOT match the real language-prefixed URLs (`/pl/order/`…); `/calculate-price/` doesn't exist (real: `/<lang>/calculate/`) | `templates/robots.txt` vs `config/urls.py` i18n_patterns |
| N10 | `services.html` title says **"O.L.A. Cleaning"** — wrong brand | `templates/core/services.html:5` |
| N11 | `lottie-player@latest` script (~300 KB, parser-blocking, between `</head>` and `<body>`) is loaded on EVERY page but NOTHING uses it: no `<lottie-player>` tag anywhere; promo banner renders only image/text | `templates/base.html:69`, grep `lottie` in templates = 1 hit (the script itself) |
| N12 | `og:image` → `static/images/favicon.png` which does not exist (dir has only favicon.ico) ⇒ 404 OG image | `base.html:33`, `ls static/images` |
| N13 | CSS backgrounds use absolute `/static/images/hero-banner.png` — bypasses manifest hashing (short cache) once P3 lands | `static/css/hero-and-popup.css:32`, `static/css/popup-form.css:32` |
| N14 | No `loading="lazy"` / `width`/`height` on any template `<img>` (CLS + eager below-fold loads) | grep `loading=` in templates = 0 |
| N15 | Rate limiting must survive 3 gunicorn workers (default LocMem cache is per-process) AND nginx proxying (REMOTE_ADDR = proxy IP ⇒ naive IP key bans everyone) | `entrypoint.sh` (3 sync workers), no CACHES in settings |

## 5. Work packages (execute in this order)

Common verification block after EVERY package (run from repo root):

```bash
docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml exec web python manage.py check
docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml exec web python manage.py makemigrations --check --dry-run
docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml exec web python manage.py test --noinput
```

Success = `System check identified no issues`, `No changes detected`, `OK`.
If the stack is not up yet, do WP0 first. For brevity below, `DC` =
`docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml`.

---

### WP0 — Baseline (owner + you)

1. OWNER runs (approved volume reset — the local `pg_data` volume is from the diverged
   migration branch; the ak guard blocks agent-run `docker volume rm`, so this is owner-only):
   ```bash
   cd /home/andreyanatolevich/Gold_Clean/Gold_Clean_Warszawa/cleaning_service
   docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml down -v
   docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml up -d --build
   ```
   ⚠️ `down -v` deletes the LOCAL dev database volume only. Production is untouched.
2. You record the deploy-check baseline:
   ```bash
   DC exec web python manage.py check --deploy
   ```
   Save the warning list into the commit message body or chat (expected warnings:
   HSTS, SSL redirect, secure cookies, referrer policy — all fixed in WP1).
3. OWNER baseline measurements (before any change): Lighthouse mobile on
   `http://localhost:8001/pl/` and `http://localhost:8001/pl/order/` (order page needs a
   calculated session — run the calculator first), plus live `https://goldclean2026.pl/pl/`.
   Save the four scores. Also:
   ```bash
   curl -sI http://localhost:8001/pl/ | grep -iE 'cache-control|strict-transport|set-cookie'
   ```
4. No commit for WP0 (nothing changed). If `staticfiles/` is stale, `DC exec web python
   manage.py collectstatic --noinput` (entrypoint already does this on start).

---

### WP1 — Transport/cookie hardening + env-driven hosts (S3, S4)

File: `config/settings.py`.

Replace the hardcoded `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` lists with:

```python
# Хосты и доверенные origin — из .env; значения для разработки добавляются только при DEBUG
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

if DEBUG:
    ALLOWED_HOSTS += ['217.154.149.215', '.ngrok-free.app']
    CSRF_TRUSTED_ORIGINS += [
        'http://217.154.149.215', 'https://217.154.149.215',
        'https://*.ngrok-free.app', 'https://*.loca.lt', 'http://*.loca.lt',
    ]
```

Keep `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')` unchanged. Add:

```python
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # preload сознательно не включаем: необратимо без отзыва через hstspreload.org
    SECURE_HSTS_PRELOAD = False
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
```

Local `.env` already has `DEBUG=True` (dev) — no local change needed. Production `.env`
lines are in §8 (owner adds them BEFORE deploy).

Tests: new `config/tests.py` (or `core/tests.py` if you prefer one place — keep it
`config/tests.py`) with `override_settings(DEBUG=False)`:
- assert `settings.SECURE_SSL_REDIRECT is True`, `SESSION_COOKIE_SECURE is True`,
  `CSRF_COOKIE_SECURE is True`, `SECURE_HSTS_SECONDS == 31536000`;
- with `override_settings(DEBUG=True, ALLOWED_HOSTS=..., CSRF_TRUSTED_ORIGINS=...)`
  re-import logic is module-level, so instead test the deployed-check path:
  `call_command('check', deploy=True)` does not raise under prod-like overrides.
  (Module-level env parsing is fine; test the `if not DEBUG` block via
  `override_settings` + `django.test.signals` is overkill — a simpler acceptable test:
  `self.assertTrue(settings.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https'))`
  plus a client GET with `SECURE_SSL_REDIRECT=True` override returns 301 to https.)

Verify: common block + `DC exec web python manage.py check --deploy` — with local
`DEBUG=True` the SECURE_* warnings remain (expected in dev); the prod behavior is proven
by the override test. Owner gate: none (no visual change).
Commit: `security: HTTPS/HSTS/secure-cookie hardening и хосты из .env`

---

### WP2 — Rate limiting (S2, N15)

1. `requirements.txt`: add `django-ratelimit==4.1.0`. First confirm availability:
   `DC exec web pip index versions django-ratelimit` — if 4.1.0 is absent, pin the newest
   4.x shown. Then `DC exec web pip install django-ratelimit==4.1.0` for the running
   container AND note that the image rebuild happens at deploy (entrypoint installs from
   requirements at build). For local durability add it to requirements and rebuild:
   `DC up -d --build web`.
2. `config/settings.py` — dedicated DB-backed cache so limits are shared across the 3
   gunicorn workers (LocMem is per-process):
   ```python
   CACHES = {
       'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
       'ratelimit': {
           'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
           'LOCATION': 'ratelimit_cache',
           'TIMEOUT': 3600,
       },
   }
   RATELIMIT_CACHE = 'ratelimit'
   ```
   `entrypoint.sh`: add `python manage.py createcachetable` right AFTER the migrate line
   (idempotent — creates the table only if missing).
3. Real client IP behind nginx (N15). New file `core/ratelimit_keys.py`:
   ```python
   # Ключ лимитера: первый адрес X-Forwarded-For, т.к. gunicorn стоит за nginx
   def client_ip(group, request):
       xff = request.META.get('HTTP_X_FORWARDED_FOR')
       if xff:
           return xff.split(',')[0].strip()
       return request.META.get('REMOTE_ADDR', '')
   ```
   ⚠️ Owner must confirm nginx sets `X-Forwarded-For` (§8 P3). Without a proxy (local dev)
   REMOTE_ADDR is used — correct.
4. Decorators (all `method='POST'`, `key=client_ip`):
   - `accounts/urls.py` — wrap the class views in the url patterns:
     ```python
     from ratelimit.decorators import ratelimit
     from core.ratelimit_keys import client_ip
     path('login/', ratelimit(key=client_ip, rate='5/m', method='POST', block=True)(
         auth_views.LoginView.as_view(template_name='accounts/login.html')), name='login'),
     path('register/', ratelimit(key=client_ip, rate='3/m', method='POST', block=True)(
         views.RegisterView.as_view()), name='register'),
     path('password-reset/', ratelimit(key=client_ip, rate='3/m', method='POST', block=True)(
         auth_views.PasswordResetView.as_view(template_name='registration/password_reset_form.html')), name='password_reset'),
     ```
   - `core/views.py::submit_lead_form` — `@ratelimit(key=client_ip, rate='3/m', method='POST', block=False)`
     and at the TOP of the function body:
     ```python
     if getattr(request, 'limited', False):
         return JsonResponse({'success': False, 'error': _('Too many requests. Please try again in a minute.')}, status=429)
     ```
     (block=False + JSON 429 because the popup JS reads `result.error` — a bare 403 page
     would break the UX.)
   - `core/views.py::calculate_price` and `calculate_window_price` — same pattern,
     `rate='30/m'`, JSON `{'error': ...}` status 429.
   - `orders/views.py::order_create` — `@ratelimit(key=client_ip, rate='10/m', method='POST', block=True)`.
   - `reviews/views.py::leave_review` — `rate='3/m'`, `block=True`.
   - **Stripe webhook: NO limiter** (Stripe retries must never be throttled).
5. Tests — new `core/tests.py`:
   - lead form: with `override_settings(RATELIMIT_ENABLE=True)` and a LocMem override for
     the `ratelimit` alias (`CACHES={'ratelimit': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}`),
     POST 4 valid leads → first 3 succeed (use `django.core.mail.outbox`-safe console
     backend; DEBUG test settings already console), 4th returns 429.
   - calculator: 31st POST within a minute → 429 (same overrides).
   - existing `orders/tests.py` must stay green (it POSTs only a few times).
   Verify: common block + the 429 loop test output. Owner gate: optional manual check —
   submit the popup form 4× quickly on `http://localhost:8001/pl/`, 4th shows the error text.
   Commit: `security: rate-limit на login/register/lead/calculator/order/review (django-ratelimit)`

---

### WP3 — Input validation + injection + swallowed errors (N3–N7, S17)

1. `core/views.py::submit_lead_form`:
   - Validate BEFORE building emails:
     ```python
     from django.core.validators import EmailValidator
     from django.core.exceptions import ValidationError as DjangoValidationError
     from django.utils.html import escape
     ```
     caps: `name` ≤ 100, `phone` ≤ 20, `email` ≤ 254 and `EmailValidator()(email)`,
     `message` ≤ 2000. On any violation return `JsonResponse({'success': False, 'error': _('Invalid data.')}, status=400)`.
     (Caps mirror `core/models.py::Lead` field lengths — comment this WHY in Russian.)
   - HTML email: interpolate `escape(name)`, `escape(phone)`, `escape(email)`,
     `escape(message)` into `html_content` (plain-text version stays raw).
   - Replace `print(f"Lead form error: {e}")` with `logger.exception('Lead form failed')`.
   - Replace `except Exception: pass` around Lead creation with
     `except Exception: logger.exception('Lead save/telegram failed')` — the client
     response stays successful (email already sent), but the failure is now visible.
   - Store `ip_address=client_ip(None, request)` and `user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000]`
     on `Lead.objects.create` (the model fields exist and are currently unused).
2. `core/telegram.py`: `from html import escape` and wrap EVERY user-controlled value in
   `notify_website_lead` (name, phone, email, message) and `notify_new_order`
   (customer_name, customer_phone, customer_email, comments, street/building/apartment,
   intercom_code) with `escape(str(value or ''), quote=False)` — `parse_mode='HTML'`
   otherwise lets a customer inject links/break the message.
3. `core/views.py::calculate_price` — bounds (named module constants next to the existing
   discount constants, comment source = "защита от отрицательных/огромных значений"):
   ```python
   MAX_SQM = 10000
   MAX_ROOMS = 50
   MAX_BATHROOMS = 50
   MAX_WINDOWS = 500
   MAX_ADDITIONAL_QUANTITY = 20
   ```
   - sqm-based branch: `sqm = int(data.get('sqm') or 0)`; if not `0 <= sqm <= MAX_SQM`
     → `JsonResponse({'error': 'Некорректные данные'}, status=400)`.
   - rooms/bathrooms: parse then require `1 <= rooms <= MAX_ROOMS`,
     `1 <= bathrooms <= MAX_BATHROOMS` else 400.
   - additional quantity: `1 <= quantity <= MAX_ADDITIONAL_QUANTITY` else 400.
   - `calculate_window_price`: keep the existing `<=0 → 1` clamp, add
     `window_count > MAX_WINDOWS → 400`.
   - Replace the bare `except:` around the profile check with
     `except Profile.DoesNotExist:` (import `from accounts.models import Profile`) — a
     missing profile is the only expected case; anything else must surface.
4. `orders/views.py::order_create`:
   - `except:` around `use_new_client_discount()` → `except Exception: logger.exception('New-client discount flag failed for order %s', order.id)`.
   - `except Exception: pass` around `notify_new_order` → `logger.exception('Telegram order notify failed for order %s', order.id)`.
5. `core/context_processors.py::promo_banner`: bare `except:` →
   `except Exception: logger.exception('promo_banner failed')` (add `logger = logging.getLogger(__name__)`).
6. `core/utils.py::send_gmail_message`: replace all `print(...)` with
   `logger.info/logger.error` (keep the same information, mask nothing new — recipients
   are already logged today; keep behavior identical).
7. Tests (`core/tests.py` extend):
   - lead with `email='not-an-email'` → 400; `message='x'*2001` → 400;
     lead with `name='<script>alert(1)</script>'` → stored/mailed ESCAPED
     (assert `'<script>'` not in the html body of `mail.outbox[0]` alternatives).
   - calculator `sqm=-5` → 400; `sqm=10001` → 400; `rooms=0` → 400;
     valid `sqm=50` still 200 (regression).
   Verify: common block. Owner gate: none.
   Commit: `security: валидация лидов/калькулятора, экранирование HTML в письмах и Telegram, логирование вместо except-pass`

---

### WP4 — Order-flow access control + webhook idempotency (N1, N2, S8)

1. `orders/models.py` — new model (append):
   ```python
   class ProcessedStripeEvent(models.Model):
       """Дедупликация webhook-событий Stripe: повторная доставка не должна менять заказ или слать письма повторно."""
       event_id = models.CharField(max_length=255, unique=True)
       processed_at = models.DateTimeField(auto_now_add=True)
   ```
   `DC exec web python manage.py makemigrations orders` → commit the migration WITH the model.
2. `orders/views.py::order_create` — right after `order.save()` (the first one, before
   payment branching): `request.session['last_order_id'] = order.id`.
3. `orders/views.py::order_success` — replace the whole order lookup with:
   ```python
   # Заказ берём только из сессии этого посетителя: раньше анонимам показывался чужой последний заказ
   order = Order.objects.filter(pk=request.session.get('last_order_id')).first()
   ```
   (Template already handles `order=None` via `|default`.)
4. `orders/views.py::create_checkout_session` — after `get_object_or_404`:
   ```python
   is_owner = request.user.is_authenticated and order.user_id == request.user.id
   is_session_order = request.session.get('last_order_id') == order.id
   if not (is_owner or is_session_order):
       raise Http404
   ```
   (`from django.http import Http404`.) Guests can still pay their own fresh order via the
   session marker; foreign ids → 404.
5. `orders/views.py::stripe_webhook` — idempotent processing:
   ```python
   from django.db import transaction
   from .models import ProcessedStripeEvent
   ...
   if event['type'] == 'checkout.session.completed':
       session = event['data']['object']
       try:
           with transaction.atomic():
               _, created = ProcessedStripeEvent.objects.get_or_create(event_id=event['id'])
               if not created:
                   return HttpResponse(status=200)  # повторная доставка Stripe — уже обработано
               order = Order.objects.get(stripe_session_id=session.get('id'))
               order.payment_status = 'paid'
               order.save()
           # письма — ПОСЛЕ фиксации транзакции, чтобы откат не оставлял отправленное письмо
           _send_order_confirmation_email(order)
           logger.info(...)
       except Order.DoesNotExist:
           logger.error(...); return HttpResponse(status=404)
       except Exception:
           logger.exception(...); return HttpResponse(status=500)
   ```
   On failure the atomic block rolls back the event row ⇒ Stripe's retry reprocesses.
   Keep the existing 400s for bad payload/signature.
6. Tests (`orders/tests.py` extend, mock Stripe — NEVER call the real API):
   - `unittest.mock.patch('orders.views.stripe.Webhook.construct_event')` returning a fake
     `checkout.session.completed` event for an order with `stripe_session_id='cs_test_x'`;
     POST `/order/webhook/` twice → order paid once, `mail.outbox` length unchanged on the
     second call, `ProcessedStripeEvent.objects.count() == 1`, both responses 200.
   - `order_success`: anonymous GET without session → page 200 and the newest order's pk
     NOT in response content; with `session['last_order_id']` set → pk present.
   - `create_checkout_session`: user A's order, anonymous GET → 404; with session marker
     → not 404 (mock `stripe.checkout.Session.create` to avoid network).
   Verify: common block + fresh-DB migrate check:
   `DC exec web python manage.py migrate --noinput` (already applied by entrypoint; the
   test run proves the new migration applies cleanly on a fresh test DB).
   Owner gate: full guest order flow on `http://localhost:8001/pl/` (calculator → order →
   cash success page shows no foreign order data).
   Commit: `security: дедупликация Stripe webhook, заказ только из своей сессии, проверка владельца checkout`

---

### WP5 — Admin dashboard correctness (N8)

File: `config/urls.py::custom_admin_index`.
- `pending_orders = Order.objects.filter(status='pending').count()` →
  `Order.objects.filter(status='new').count()` with a Russian comment:
  `# 'pending'/'confirmed' нет в Order.STATUS_CHOICES — считаем новые заказы` .
- Revenue: `status__in=['completed', 'confirmed']` → **owner decision D2** (§7).
  Recommended default: `status='completed'` only. Implement the default, flag it in chat.
- Do NOT touch `calendar_api` (staff-gated, works; the `float()` there is display-only).
Tests: `config/tests.py` — create orders with statuses new/completed/canceled, call the
admin index as superuser (`client.force_login`), assert `response.context['stats']['pending_orders']`
counts the new ones and revenue equals the completed sum.
Verify: common block. Owner gate: `http://localhost:8001/admin/` dashboard shows non-zero
"pending" with a fresh test order.
Commit: `fix: дашборд админки считает реальные статусы заказов (new/completed)`

---

### WP6 — Static pipeline: manifest storage + dead/pinned third-party assets (P3, S7, P2, N11)

1. `config/settings.py`:
   ```python
   # Манифест с хешами только в prod: в DEBUG whitenoise отдаёт файлы напрямую
   STATICFILES_STORAGE = (
       'whitenoise.storage.CompressedStaticFilesStorage' if DEBUG
       else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
   )
   WHITENOISE_AUTOREFRESH = DEBUG
   ```
   Whitenoise 6.6 automatically serves hashed files with
   `Cache-Control: max-age=31536000, immutable` under manifest storage.
2. `templates/base.html`:
   - **DELETE line 69 entirely** (the `lottie-player@latest` script between `</head>` and
     `<body>`). Nothing renders `<lottie-player>` (verified by grep). This removes ~300 KB
     of parser-blocking JS from every page.
   - Pin every floating CDN version (keep jsdelivr as the single CDN):
     | asset | current | pin to |
     |---|---|---|
     | flatpickr css | `npm/flatpickr` (floating) | `npm/flatpickr@4.6.13/dist/flatpickr.min.css` |
     | flatpickr js | `npm/flatpickr` (floating) | `npm/flatpickr@4.6.13` |
     | flatpickr l10n | `unpkg.com/flatpickr/dist/l10n/{{ LANGUAGE_CODE }}.js` | `cdn.jsdelivr.net/npm/flatpickr@4.6.13/dist/l10n/{{ LANGUAGE_CODE }}.js` |
     | glightbox css+js | floating | `npm/glightbox@3.3.0/dist/...` (confirm newest 3.x via `npm view glightbox versions` if available, else 3.3.0) |
     | swiper css+js | `swiper@9` | `swiper@9.4.1` |
     | bootstrap 5.3.3, flag-icons 6.6.6, bootstrap-icons 1.11.3, tsparticles 3.1.0 | already pinned | leave |
   - Add SRI to every CDN `<link>`/`<script>`: fetch each pinned URL and compute
     ```bash
     curl -s '<URL>' | openssl dgst -sha384 -binary | openssl base64 -A
     ```
     then `integrity="sha384-<hash>" crossorigin="anonymous"`. (Owner decision D3:
     keep CDN+SRI vs self-host — default CDN+SRI.)
   - Add `<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>` in `<head>`
     before the stylesheet links.
   - The body-end `<script src>` tags: add `defer` is NOT needed (they are already at body
     end); leave order as-is so inline scripts keep working.
3. ⚠️ Interaction with WP7: manifest storage only rewrites RELATIVE `url()` refs inside
   CSS. The absolute `/static/images/hero-banner.png` refs are fixed in WP7 — do WP7
   immediately after WP6 (same owner session).
4. Verify: common block +
   ```bash
   DC exec web python manage.py collectstatic --noinput
   curl -s http://localhost:8001/pl/ | grep -c lottie   # expected: 0
   ```
   Prod-mode proof (hashed names + immutable) — run once with DEBUG=False override is NOT
   possible via env without touching .env; instead prove in tests:
   `override_settings(DEBUG=False, STATICFILES_STORAGE='whitenoise.storage.CompressedManifestStaticFilesStorage')`
   + `call_command('collectstatic', interactive=False, verbosity=0)` in a temp STATIC_ROOT
   (`override_settings(STATIC_ROOT=tmpdir)`), then assert a hashed filename exists in the
   manifest (`django.contrib.staticfiles.storage.staticfiles_storage.hashed_name('css/style.css')`
   returns a name containing a hash). Keep this test small; skip if collectstatic in tests
   proves flaky — then the owner verifies on prod after deploy (§9 curl).
   Owner gate: `http://localhost:8001/pl/` — page renders identically, calendar/datepickers
   on `/pl/order/create/` still work, gallery lightbox on index still opens.
   Commit: `perf: manifest-хеши статики, удалён мёртвый lottie-скрипт, пины версий CDN + SRI`

---

### WP7 — Images: convert oversized PNGs, lazy loading, upload compression (P1, P6, N13, N14)

Current weights (verified): `logo-new-year.png` 2.97 MB (displayed max-height 120px
desktop / 70px mobile), `kitchen_main.png` 1.8 MB (max-height 400px), `hero-banner.png`
293 KB (CSS background), `house_icon.png` 224 KB, `logo.png` 49 KB.

1. New script `scripts/convert_static_images.py` (permanent artifact, Pillow is already
   in requirements). It must, idempotently:
   - `logo-new-year.png` → resize to height **240px** (2× the 120px display) →
     `static/images/logo-new-year.webp` (quality 85, method 6);
   - `logo.png` → height 240px → `static/images/logo.webp`;
   - `kitchen_main.png` → width **1200px** → `static/images/kitchen_main.webp`;
   - `hero-banner.png` → width **1920px** → `static/images/hero-banner.webp`;
   - `house_icon.png` → first grep usage in templates/css; if used, convert to width
     600px webp and update refs; if unused, report and leave (deletion = owner call);
   - print before/after byte sizes; keep aspect ratio (`Image.thumbnail`);
   - do NOT delete the PNG originals in the script — after templates are updated and the
     owner confirms the visuals, `git rm` the replaced PNGs in the same commit.
   Run: `DC exec web python scripts/convert_static_images.py`.
2. Update references (grep to find them all):
   - `templates/base.html`: `images/logo-new-year.png` → `.webp` (2 places: desktop +
     mobile header), `images/logo.png` → `images/logo.webp` (header desktop/mobile,
     offcanvas title, popup header — 4 places).
   - `templates/core/kitchen_cleaning.html:20`: `kitchen_main.png` → `.webp`, add
     `loading="lazy" decoding="async"` and explicit `width`/`height` attributes matching
     the converted file's aspect (read via Pillow in the script output).
   - `static/css/hero-and-popup.css:32` and `static/css/popup-form.css:32`:
     `url('/static/images/hero-banner.png')` → `url('../images/hero-banner.webp')`
     (RELATIVE so manifest storage rewrites it to the hashed name — N13).
   - Header logo `<img>`: add `fetchpriority="high"` + `width`/`height` (CLS).
   - Index gallery/reviews images (`templates/core/index.html`): add
     `loading="lazy" decoding="async"` to below-fold `<img>` tags (gallery before/after,
     cleaning areas). Do NOT lazy-load the header logo.
3. Upload compression (P6): new file `core/image_pipeline.py`:
   ```python
   """Сжатие загружаемых изображений: оригиналы с телефона весят по 5-10 МБ."""
   from PIL import Image

   MAX_UPLOAD_SIZE = 1600
   JPEG_QUALITY = 85

   def compress_image(path):
       with Image.open(path) as img:
           fmt = img.format
           if fmt == 'GIF':
               return  # анимацию не трогаем
           img.thumbnail((MAX_UPLOAD_SIZE, MAX_UPLOAD_SIZE))
           if fmt == 'JPEG':
               img.save(path, format=fmt, quality=JPEG_QUALITY, optimize=True)
           else:
               img.save(path, format=fmt, optimize=True)
   ```
   - `gallery/models.py::GalleryImage.save`: call `super().save(...)` first, then
     `compress_image(self.before_image.path)` / `after_image.path` when the fields are set
     (guard `if self.before_image:`). Same for `core/models.py::CleaningArea.save`.
   - New management command `core/management/commands/compress_media.py`: iterate all
     `GalleryImage` + `CleaningArea` rows, compress existing files, print per-file
     before/after sizes. The OWNER runs this on the server after deploy (§9) — you run it
     locally only on dev data.
4. Tests: `gallery/tests.py` — create a `GalleryImage` with a generated 3000×2000 JPEG
   (Pillow in-memory → `SimpleUploadedFile`), save, assert the stored file's longest side
   ≤ 1600 (open with Pillow from `instance.before_image.path`).
5. Verify: common block + `DC exec web python manage.py collectstatic --noinput` +
   `ls -laS static/images | head` (webp files present, sizes sane: logo ≤ ~30 KB,
   kitchen ≤ ~250 KB, hero ≤ ~150 KB target).
   Owner gate (MANDATORY, visual): `http://localhost:8001/pl/` (logo sharp on desktop AND
   mobile, hero background visible in popup), `/pl/kitchen-cleaning/` (photo quality),
   new-year theme toggle in admin → logo-new-year renders. Compare against the WP0
   Lighthouse scores; re-run Lighthouse mobile on `/pl/`.
   Commit: `perf: WebP-конвертация тяжёлых PNG, lazy-loading, сжатие загрузок до 1600px`

---

### WP8 — JSON-LD structured data (E2)

Approach: build the JSON **in the view** with `json.dumps` (avoids the Django localized
number bug entirely — a Decimal rendered in a template under `pl` locale becomes
`"100,00"` and breaks schema.org; `json.dumps` always emits dot-decimals).

1. New file `core/structured_data.py`:
   ```python
   """JSON-LD для поисковиков: LocalBusiness + услуги с ценами (schema.org)."""
   import json
   from decimal import Decimal

   BUSINESS = {
       '@context': 'https://schema.org',
       '@type': 'LocalBusiness',
       'name': 'Gold Clean',
       'url': 'https://goldclean2026.pl/',
       'telephone': '+48781628269',
       'priceRange': '$$',
       'address': {
           '@type': 'PostalAddress',
           'addressLocality': 'Warszawa',
           'addressCountry': 'PL',
       },
       'geo': {'@type': 'GeoCoordinates', 'latitude': 52.2297, 'longitude': 21.0122},
       'areaServed': {'@type': 'City', 'name': 'Warszawa'},
       'openingHoursSpecification': [{
           '@type': 'OpeningHoursSpecification',
           'dayOfWeek': ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'],
           'opens': '08:00', 'closes': '20:00',
       }],
   }

   def localbusiness_jsonld(services):
       data = dict(BUSINESS)
       data['makesOffer'] = [
           {
               '@type': 'Offer',
               'itemOffered': {'@type': 'Service', 'name': str(s.name)},
               'price': float(s.base_price),
               'priceCurrency': 'PLN',
           }
           for s in services
       ]
       return json.dumps(data, ensure_ascii=False)
   ```
   Opening hours = owner decision D4 (default 08:00–20:00 daily — flag in chat).
   `float()` here is JSON serialization only, not money math (comment this WHY).
2. `core/views.py::index` and `about_view`: add
   `'jsonld': localbusiness_jsonld(main_services)` to context (about: pass
   `Service.objects.filter(is_active=True)`).
3. Templates `core/index.html` + `core/about.html`: inside `{% block content %}` top (or a
   new `{% block jsonld %}` in base `<head>` — your choice, keep it one place):
   ```html
   {% if jsonld %}<script type="application/ld+json">{{ jsonld|safe }}</script>{% endif %}
   ```
   `|safe` is correct here: the payload is built by `json.dumps` from DB values, no user
   input. Do NOT use this pattern for anything user-generated.
4. Tests (`core/tests.py`): GET `/pl/` → extract the `application/ld+json` block with a
   regex, `json.loads` it, assert `@type == 'LocalBusiness'`, and for a service with
   `base_price=Decimal('100.00')` assert the offer price `== 100.0` (number, dot-decimal —
   regression against the locale bug). Repeat under `override_settings(LANGUAGE_CODE='ru')`
   via `translation.override('ru')` to prove locale-independence.
5. Verify: common block. Owner gate: paste `http://localhost:8001/pl/` source into
   https://search.google.com/test/rich-results (or validate the JSON locally with
   `python -m json.tool`); after deploy — Rich Results Test on the live URL.
   Commit: `seo: JSON-LD LocalBusiness + Offers с ценами на главной и about`

---

### WP9 — SEO head & robots fixes (E1, E6, E7, N9, N10, N12)

1. `templates/core/services.html:5`: `"Our Services" - O.L.A. Cleaning` →
   `{% trans "Our Services" %} - Gold Clean` (N10 — wrong brand).
2. `templates/base.html` hreflang loop — add x-default AFTER the loop:
   ```html
   <link rel="alternate" hreflang="x-default" href="https://goldclean2026.pl/pl{{ request.path|slice:'3:' }}" />
   ```
   (`prefix_default_language=True` ⇒ every i18n path starts with `/xx/`; `slice:'3:'`
   strips it. base.html is only used by i18n pages — admin templates extend admin bases.)
3. `templates/base.html` — add a robots block in `<head>` after the description meta:
   ```html
   {% block meta_robots %}{% endblock %}
   ```
   Then add `{% block meta_robots %}<meta name="robots" content="noindex, nofollow">{% endblock %}`
   to: `accounts/login.html`, `accounts/register.html`, `accounts/order_list.html`,
   `accounts/order_detail.html`, `accounts/order_edit.html`, `accounts/cancel_order_confirm.html`,
   `orders/create_order.html`, `orders/order_success.html`, `orders/payment_success.html`,
   `orders/payment_cancel.html`, `reviews/leave_review.html`, `reviews/review_success.html`,
   all 4 `registration/password_reset_*.html`. Check `404.html`/`500.html` already carry
   noindex (added in step 1) — if not, add.
4. `templates/robots.txt` — replace the Disallow block (N9: paths are language-prefixed):
   ```
   User-agent: *
   Allow: /

   Disallow: /admin/
   Disallow: /*/accounts/
   Disallow: /*/order/
   Disallow: /*/reviews/leave/
   Disallow: /*/reviews/success/
   Disallow: /*/submit-lead/
   Disallow: /*/calculate/
   Disallow: /*/calculate-windows/

   Sitemap: https://goldclean2026.pl/sitemap.xml
   Llms-Txt: https://goldclean2026.pl/llms.txt
   ```
5. OG image (E1/N12) — TWO parts:
   a. You: change the `og_image` block default in `base.html` from
      `...{% static 'images/favicon.png' %}` to `...{% static 'images/og-image.jpg' %}`.
   b. OWNER generates `static/images/og-image.jpg` (1200×630, JPEG, target < 200 KB) with
      this Qwen Image prompt (do not generate it yourself):
      > Flat vector illustration, wide 1200×630 banner, solid dark charcoal background
      > (#1a1a1a). Elegant gold (#B89E40) line-art of a sparkling clean apartment interior:
      > sofa, window with shine marks, a spray bottle and bubbles, subtle gold sparkles.
      > Minimalist premium style, generous margins, no text, no letters, no watermark.
      > Negative: photorealism, gradients mesh, clutter, red, blue, green neon.
      After the owner drops the file: check metadata only (`file`, `ls -la`, Pillow size),
      flag if > 300 KB or wrong dimensions, then `DC exec web python manage.py collectstatic --noinput`.
      ⚠️ Do not commit the og:image change referencing a missing file — sequence: owner
      file first, then your template edit, same commit.
6. Translation completeness (E7) — REPORT ONLY, no mass edits:
   ```bash
   DC exec web python manage.py makemessages -a
   for l in en pl ru uk; do echo "== $l =="; grep -c 'msgstr ""' locale/$l/LC_MESSAGES/django.po; done
   ```
   Post the per-locale untranslated counts; the owner decides what to translate later.
   Revert any .po churn you don't intend (`git checkout -- locale/` is blocked by the
   guard — instead `git restore locale/` may also be blocked; if so, leave the refreshed
   .po files OUT of the commit by staging explicit paths only, and report the dirty files).
7. Tests (`core/tests.py`): GET `/pl/` contains `hreflang="x-default"`; GET `/pl/services/`
   title contains `Gold Clean` and NOT `O.L.A.`; GET `/robots.txt` contains `/*/order/`;
   GET `/pl/accounts/login/` contains `noindex`.
8. Verify: common block + `curl -s http://localhost:8001/robots.txt`.
   Owner gate: view-source on `/pl/` (hreflang ×5 incl. x-default, og:image URL),
   `/pl/services/` title; after deploy — Facebook/LinkedIn OG debugger + Search Console
   hreflang report.
   Commit: `seo: x-default, noindex служебных страниц, robots под языковые префиксы, брендинг title, og-image`

---

### WP10 — Cookie consent actually gates GTM (E9, RODO)

Current state: banner + `localStorage.cookieConsent` exist, but the GTM snippet in
`base.html` `<head>` fires on every load regardless.

1. New file `static/js/gtm-consent.js`:
   ```javascript
   // GTM загружается только после согласия (RODO): баннер вызывает window.loadGTM
   window.loadGTM = function () {
       if (window.__gtmLoaded) return;
       window.__gtmLoaded = true;
       (function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
       new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
       j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
       'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
       })(window,document,'script','dataLayer','GTM-K7BKQ53X');
   };
   if (localStorage.getItem('cookieConsent') === 'accepted') { window.loadGTM(); }
   ```
2. `templates/base.html`:
   - DELETE the inline GTM snippet from `<head>` (lines ~10–16); replace with
     `<script src="{% static 'js/gtm-consent.js' %}" defer></script>`.
   - DELETE the GTM `<noscript><iframe ...></noscript>` block after `<body>` — it cannot
     be consent-gated (owner decision D5, default: remove; note it in the privacy page
     follow-up).
   - In the existing cookie-banner inline script: inside the accept handler add
     `if (window.loadGTM) { window.loadGTM(); }` after `localStorage.setItem(...)`.
     Decline handler unchanged (never loads GTM).
   - The GA4 event-tracking script at the bottom stays: without GTM it only pushes to a
     local `dataLayer` array (no network). Add a one-line Russian comment saying so.
3. Tests: GET `/pl/` — assert `googletagmanager.com/gtm.js` NOT in the initial HTML
   (it now lives in the external JS file); assert `gtm-consent.js` IS referenced.
4. Verify: common block. Owner gate (MANDATORY, browser): fresh incognito on
   `http://localhost:8001/pl/` → DevTools Network: NO `gtm.js` request before consent;
   click Accept → `gtm.js` appears; reload → loads immediately; Decline path → never loads.
   Commit: `security/seo: GTM загружается только после cookie-согласия (RODO)`

---

### WP11 — gunicorn threads + DB indexes (P5, P7)

1. `entrypoint.sh` gunicorn block:
   ```sh
   exec gunicorn config.wsgi:application \
       --bind 0.0.0.0:8000 \
       --workers 3 \
       --worker-class gthread \
       --threads 4 \
       --timeout 60 \
       --access-logfile - \
       --error-logfile -
   ```
   WHY comment (Russian): Stripe/Gmail/Telegram calls block a worker; threads keep the
   site responsive during external API latency. `--timeout 60` covers slow Gmail API calls.
2. `orders/models.py::Order.Meta` add:
   ```python
   indexes = [
       models.Index(fields=['cleaning_date', 'status'], name='order_date_status_idx'),
       models.Index(fields=['user', '-created_at'], name='order_user_created_idx'),
   ]
   ```
   `core/models.py::Lead.Meta` add:
   ```python
   indexes = [
       models.Index(fields=['status', '-created_at'], name='lead_status_created_idx'),
   ]
   ```
   `DC exec web python manage.py makemigrations orders core` — commit migrations with models.
   (Hot queries: admin dashboard date/status filters, `order_list` user+created_at,
   lead sync status filters.)
3. Tests: existing suite green; index existence proven by the migration applying on the
   fresh test DB. Optional: `DC exec db psql -U $DB_USER -d $DB_NAME -c '\d orders_order'`
   is NOT runnable without env creds — skip; the test-DB migrate is sufficient proof.
4. Verify: common block + restart web (`DC restart web`) + `curl -sI http://localhost:8001/pl/`
   returns 200. Owner gate: none.
   Commit: `perf: gunicorn gthread 4 потока, индексы Order(cleaning_date,status) и Lead(status,created_at)`

---

### WP12 — Final verification + deploy package (no code unless fixes needed)

1. Full run:
   ```bash
   DC exec web python manage.py check
   DC exec web python manage.py check --deploy
   DC exec web python manage.py makemigrations --check --dry-run
   DC exec web python manage.py test --noinput
   DC exec web python manage.py collectstatic --noinput
   curl -s http://localhost:8001/robots.txt
   curl -sI http://localhost:8001/llms.txt
   curl -s http://localhost:8001/sitemap.xml | grep -c '<loc>'   # expected: 24 (6 views × 4 langs)
   ```
2. OWNER final browser gates (name every URL in your report):
   - `http://localhost:8001/pl/` + `/en/` + `/ru/` + `/uk/` — layout, logo, hero, consent
     banner flow, calculator, popup lead form (4th rapid submit → rate-limit message).
   - `/pl/order/create/` (after calculating) — datepicker works; guest cash order →
     success page; `/pl/kitchen-cleaning/`; `/pl/reviews/leave/`; login/register.
   - Lighthouse mobile AFTER on `/pl/` and `/pl/order/` — compare with WP0 scores.
3. Update `STATE.md` (Done/Next/Decisions) and mark the AUDIT_PLAN items closed.
4. Prepare (do NOT run) the deploy sequence §9 and hand it to the owner.
   Commit: `docs: STATE и итоги audit step 2`

## 6. Audit items intentionally deferred (parking lot, owner decides later)

- P9 bootstrap-icons subsetting / SVG sprite (after P1–P3 wins are measured).
- S9 moving `/admin/` to a secret path (optional; staff gate + logging already in place).
- P4 caching `promo_banner` context processor (tiny table; measure first).
- Self-hosting CDN assets (D3 default = CDN + SRI).
- Mass translation of fuzzy/untranslated .po strings (WP9 reports counts only).
- `django-apscheduler` removal (installed, unused — harmless).

## 7. Owner decisions (defaults recommended — confirm or override before the WP)

| # | Decision | Default |
|---|----------|---------|
| D1 | Keep raw IP `217.154.149.215` in prod ALLOWED_HOSTS? | No — domain + www only (IP stays in DEBUG) |
| D2 | Revenue month = which statuses? | `completed` only ('confirmed' doesn't exist) |
| D3 | CDN + SRI vs self-host third-party JS/CSS | CDN + SRI now, self-host later |
| D4 | JSON-LD opening hours | Mo–Su 08:00–20:00 |
| D5 | GTM noscript iframe (can't be consent-gated) | Remove |
| D6 | HSTS preload | Off (irreversible-ish; revisit after stable HTTPS) |

## 8. OWNER-only preconditions (you prepare the text, owner executes)

- **P1 — Telegram token (BLOCKS DEPLOY of step 1 already committed):** the old token
  `8709…` leaked in git history. Owner: @BotFather → `/revoke` → new token. Then add to
  the SERVER `.env` (and local `.env` for dev notifications):
  ```
  TELEGRAM_BOT_TOKEN=<new token>
  TELEGRAM_CHAT_IDS=<comma-separated ids>
  ```
  Until this is done, prod Telegram notifications are dead after deploy (settings now
  read env only).
- **P2 — new prod env lines** (server `.env`, before WP1 deploy):
  ```
  ALLOWED_HOSTS=goldclean2026.pl,www.goldclean2026.pl
  CSRF_TRUSTED_ORIGINS=https://goldclean2026.pl,https://www.goldclean2026.pl
  ```
  (Add `,217.154.149.215` / `http://217.154.149.215` only if D1 says keep IP access.)
- **P3 — nginx check (BLOCKS WP2 correctness + WP1 SSL redirect):** on the server, confirm
  the site's nginx location has:
  ```
  proxy_set_header X-Forwarded-Proto $scheme;
  proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  proxy_set_header Host $host;
  ```
  Without `X-Forwarded-Proto`, `SECURE_SSL_REDIRECT` creates a redirect loop; without
  `X-Forwarded-For`, rate limits see one IP for everyone. Owner pastes the nginx config
  block into chat for verification BEFORE deploy.
- **P4 — OG image** generation (prompt in WP9.5b) → `static/images/og-image.jpg`.
- **P5 — GitHub repo visibility check** (PII history decision from step 1 still open).
- **P6 — push approval + server-sync question** (§2 rule 11).

## 9. Deploy sequence (OWNER-RUN, prepared — never executed by you)

Preconditions: §8 P1–P3 done; WP12 gates passed; owner approved push; server has no
newer unpushed edits (ask!).

**Machine: LOCAL dev box, user andreyanatolevich, repo dir:**
```bash
cd /home/andreyanatolevich/Gold_Clean/Gold_Clean_Warszawa/cleaning_service
git log --oneline origin/main..main        # review what will be pushed
git push origin main
```

**Machine: PRODUCTION server, root@217.154.149.215, repo /root/goldclean:**
```bash
cd /root/goldclean
git pull origin main
# ⚠️ КРИТИЧЕСКИЙ ШАГ: requirements.txt изменился (django-ratelimit) — нужен rebuild,
# простой restart НЕ установит пакет и уронит сайт при старте.
docker compose up -d --build web
docker compose logs --tail 50 web          # migrate + createcachetable + collectstatic + gunicorn OK
```

**Verification from any machine (live site):**
```bash
curl -sI https://goldclean2026.pl/pl/ | grep -iE 'strict-transport|cache-control|location'
curl -s https://goldclean2026.pl/robots.txt
curl -sI https://goldclean2026.pl/llms.txt
curl -s https://goldclean2026.pl/sitemap.xml | grep -c '<loc>'
```
Expected: HSTS header present, no redirect loop, robots/llms 200, sitemap 24 URLs.
Then owner browser pass on the live site: consent flow, calculator, guest order (cash),
Telegram notification arrives with the NEW token, admin dashboard, OG debugger,
Rich Results Test, Lighthouse mobile before/after.
Optional server one-off (owner): `docker compose exec web python manage.py compress_media`
to shrink existing gallery uploads.

## 10. Definition of done

- All WP1–WP12 committed on local `main`, each with its tests green
  (`manage.py test --noinput` = OK) and `check` / `makemigrations --check` clean.
- Owner browser gates passed locally; Lighthouse after-scores recorded and better than
  baseline (target: mobile Performance ≥ 85 on `/pl/`, page weight drop ≥ 3 MB from P1).
- Deploy executed BY THE OWNER with §8 preconditions satisfied; live curl checks pass.
- `STATE.md` updated; AUDIT_PLAN.md items annotated closed/deferred.
- Nothing pushed by the agent; production never touched by the agent; no secret ever
  read/printed; no live Stripe/email calls.
