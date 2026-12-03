# Gold Clean — Telegram Lead Bot: Execution Plan for GLM-5.3

Prepared 2026-12-03 from a full re-read of the code at HEAD `16ec955` (main, clean tree
except an uncommitted STATE.md handoff update — leave it alone until WP5). This document
is **self-contained**: you (GLM-5.3) are the coding model. The owner pastes this file and
approves each work package. Do the work packages in order, one commit per package, never push.

Repo root (all paths below are relative to it):
`/home/andreyanatolevich/Gold_Clean/Gold_Clean_Warszawa/cleaning_service`

---

## 1. Mission

When a lead arrives (website pop-up form or Instagram/Facebook lead ads), the company gets
its existing internal Telegram notification — unchanged. NEW: the lead gets a free,
ToS-safe way to continue the conversation in Telegram:

1. After the website form succeeds, the success popup shows a button
   **"Otrzymaj odpowiedź na Telegramie"** → `https://t.me/<BOT_USERNAME>?start=<token>`.
   The same link is added to the confirmation email the lead already receives, and a
   similar email is sent to Instagram leads (they have email addresses in the Google Sheet).
2. The lead presses **Start** → our bot (the SAME bot that already sends internal
   notifications) instantly sends a personalized greeting in the lead's language with
   **inline buttons**: service choice → frequency → contact preference. Choices are saved
   on the `Lead`; the company chat gets a structured summary.
3. A URL button opens the **existing website calculator** (`/<lang>/#calculator-section`)
   so the full order/pricing/Stripe flow is reused, never duplicated in chat.
4. Any free-text message from the lead gets an **instant auto-reply** (keyword routing:
   price / date / hours → canned answer + buttons; anything else → polite default) and is
   **forwarded to the company chat** with a CRM link.

Why this design (decided with the owner, do not revisit): Telegram bots CANNOT initiate
chats by phone number — only users who pressed Start can be messaged. A paid SMS gateway
was rejected (must be free). A Telethon "userbot" was rejected (ban risk, needs a SIM).
This opt-in design is free, ToS-safe, and fits the existing gunicorn-only stack:
one webhook view, raw `requests`, **zero new Python dependencies, no new worker process**.

## 2. Hard rules (non-negotiable)

1. **Stack:** Django 4.2.25, Python 3.11, PostgreSQL 15, Docker Compose (`web` + `db`),
   pip + `requirements.txt`. Everything runs through compose. Do NOT add dependencies.
2. **Local ports:** `gym_app` occupies 8000/5432 on this machine. Use the override file
   `.qwen/tmp/compose.local-ports.yml` (web → **8001**, db → 5433). All compose commands
   below already include it. Local site: `http://localhost:8001/pl/`.
3. **Secrets:** `.env` is denied to your tools — never read it, never print it, never
   hardcode secrets. New env vars are given to the OWNER as lines to add (§6).
4. **Never:** live Telegram Bot API calls (sendMessage/setWebhook/getMe…) from dev or
   tests — mock `requests.post` in every test; no live Stripe/SMTP; nothing on the
   production server (`217.154.149.215` / `goldclean2026.pl`) or its DB. `setWebhook`
   is owner-run on prod only (§7). Deploys are owner-run.
5. **Git:** work on `main`, `git add <explicit paths>` (never `-A`/`.`), commit accepted
   steps, **never push**. Commit messages: one line, Russian, `<scope>: <что сделано>`.
6. **Code comments/docstrings:** Russian, explain WHY only. Follow existing file style.
   **Every Python function you touch or add gets type annotations** (owner rule).
7. **Money:** `Decimal(10,2)`; never float for money math. `USE_TZ` → `timezone.now()` only.
8. **Migrations:** never edit an applied migration. New model change ⇒ `makemigrations`
   in the same commit. Verify with `makemigrations --check --dry-run` ("No changes detected").
9. **Tests:** always `--noinput`. Keep ALL existing tests green (core, orders, products,
   accounts…). Add the tests specified per package.
10. **Micro-steps:** one work package at a time; after each, show the decisive verification
    output and wait for the owner before the next. Do not refactor working code beyond
    what a package specifies. Park out-of-scope ideas as `📌 parking_lot:` lines.
11. **Server-sync rule:** the owner also edits code directly on the server. Before the
    final push (§7), ASK the owner whether the server has newer unpushed changes.
12. **Telegram-specific safety:**
    - Webhook verifies `X-Telegram-Bot-Api-Secret-Token` with `hmac.compare_digest`;
      wrong/missing secret → 403, no processing.
    - Webhook ALWAYS returns HTTP 200 fast for accepted updates (Telegram retries on
      non-200 → retry storms). Exceptions are logged, never raised to Telegram.
    - All user-supplied data in outgoing HTML messages goes through `core.telegram._esc`.
    - Never log the bot token, webhook secret, or full start tokens.
    - `callback_data` ≤ 64 bytes; message text ≤ 4096 chars; URL buttons https-only.
    - Throttle: max 30 updates/min per `chat_id` via the existing `ratelimit` cache alias;
      excess updates are dropped with a log line (still HTTP 200).

## 3. Verified current state (facts you can trust, re-check only if a file changed)

- **Website lead flow:** `templates/base.html` pop-up form → JS `fetch("{% url 'submit_lead_form' %}")`
  (~line 697) → `core/views.py::submit_lead_form` (`@require_POST @csrf_protect
  @ratelimit(key=client_ip, rate='3/m', block=False)`) → validation → admin HTML email +
  client plain-text confirmation email (`client_text` f-string, `fail_silently=True`) →
  `Lead.objects.create(source='website', status='new', …)` → `notify_website_lead(name,
  phone, email, message)` → `JsonResponse({'success': True})`.
  **Existing gap:** the JS stores `result.lead_id` in sessionStorage but the view never
  returns `lead_id` — WP3 fixes this as a side effect.
- **Success popup markup:** `templates/base.html` `<div class="popup-success" id="popupSuccess">`
  (~line 549) contains `#popupGoCalculator` (`<a href="#calculator-section" class="popup-success-btn">`).
  The new Telegram button goes next to it.
- **Instagram leads:** `core/management/commands/sync_leads.py` (server cron) →
  `Lead.objects.create(sheets_row_id=i, …)` → `notify_new_lead(Lead.objects.get(sheets_row_id=i))`.
  Dedup by unique `sheets_row_id`. No client email is sent today.
- **Telegram util:** `core/telegram.py` — `send_telegram(message, parse_mode='HTML')`
  posts to `https://api.telegram.org/bot{token}/sendMessage` for every `TELEGRAM_CHAT_IDS`,
  timeout=10, errors logged not raised; `_esc(value)` escapes user data. Send-only:
  no webhook, no getUpdates, no python-telegram-bot. Settings: `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_IDS` from env (`config/settings.py` ~line 214).
- **Lead model:** `core/models.py::Lead` — `name`, `phone` CharField(20), `email`,
  `message`, `status` (new/contacted/converted/cancelled), `source`
  (website/instagram/facebook/other), `service_name`, `sheets_row_id` (unique),
  `lead_received_at`, `admin_notes`. NO language or Telegram fields yet.
- **SiteConfiguration:** `core/models.py::SiteConfiguration(SingletonModel)` (django-solo),
  `get_solo()`; admin `core/admin.py::SiteConfigurationAdmin(SingletonModelAdmin)` (line ~122).
  `LeadAdmin` at line ~211 (fieldsets, `list_display`, actions incl. `mark_contacted`).
- **Service model:** `products/models.py::Service` — `name` (translated via
  modeltranslation, `products/translation.py`), `slug`, `base_price`, `is_active`, `order`.
  `str(service)` returns the name in the ACTIVE language.
- **Order frequency values:** `one_time`, `weekly`, `bi_weekly`, `monthly`
  (`orders/models.py::Order.frequency`, default `one_time`).
- **Calculator:** homepage `templates/core/index.html` `<div id="calculator-section">`
  (line ~91), form GET → `orders:order_create`. Public URL: `https://goldclean2026.pl/<lang>/#calculator-section`.
- **URLs:** `config/urls.py` has a non-i18n block (precedent: `path('order/webhook/',
  stripe_webhook, name='stripe_webhook_direct')`) and `i18n_patterns(...,
  prefix_default_language=True)` for core/orders/reviews/accounts. The Telegram webhook
  goes into the NON-i18n block (Telegram posts to one fixed URL).
- **Languages:** `LANGUAGE_CODE='pl'`, `LANGUAGES` = pl/en/ru/uk, modeltranslation
  primary `pl`. `translation.get_language()` inside `submit_lead_form` returns the
  language of the page the form was submitted from (`/pl/…`, `/ru/…`, …).
- **Tests convention:** `core/tests.py` — `TestCase` + `@override_settings(**RATELIMIT_TEST_SETTINGS)`
  (LocMem caches for `default`+`ratelimit`, locmem email backend), posts to
  `/pl/submit-lead/`. `orders/tests.py` has the calculator→order flow test.
- **Entrypoint:** `entrypoint.sh` waits for db, creates it if missing, runs
  `migrate --noinput`, `createcachetable`, `collectstatic --noinput`, then gunicorn
  (3 workers, gthread, 4 threads). Migrations apply automatically on container (re)start.
- **Test command** (used by every WP):
  `docker compose -f docker-compose.yml -f .qwen/tmp/compose.local-ports.yml exec -T web python manage.py test --noinput`
- **Prod deploy precedent:** owner pushes → server pulls → `docker compose up -d --build web`
  → wait for gunicorn → curl gates. The assistant never touches prod.

## 4. Feature design (locked)

### 4.1 Deep-link token
Opaque random token per lead, stored in DB (no crypto parsing, revocable, fits Telegram's
64-char start-param limit): `Lead.tg_token = secrets.token_urlsafe(16)` (22 chars, unique).
Link: `https://t.me/{TELEGRAM_BOT_USERNAME}?start={lead.tg_token}`.
Existing leads get tokens via a data migration.

### 4.2 Funnel (inline keyboards, all copy in the lead's language)
- `/start <token>` → save `tg_chat_id`, `tg_opted_in_at` → greeting (personalized with
  `{name}`, from `SiteConfiguration`) + **service buttons** built from
  `Service.objects.filter(is_active=True).order_by('order')` under
  `translation.override(lead.language)`; `callback_data='svc:<pk>'`; plus an "other /
  contact manager" button (`callback_data='other'`).
- `svc:<pk>` → save choice → edit message → **frequency buttons** (`freq:one_time`,
  `freq:weekly`, `freq:bi_weekly`, `freq:monthly`, `freq:skip`).
- `freq:*` → save → edit message → **contact preference**: "please call me"
  (`call:yes`), URL button "open calculator"
  (`https://goldclean2026.pl/{lead.language}/#calculator-section`), and an invitation to
  just type a question.
- `call:yes` (or `other`) → save → final thank-you message → **company notification once**
  (guard: `tg_state='done'`) via `core.telegram.send_telegram`: lead name/phone, chosen
  service/frequency, CRM link `https://goldclean2026.pl/admin/core/lead/<pk>/change/`.
- Every callback gets `answerCallbackQuery` (stops the client spinner). Step transitions
  use `editMessageText`; if editing fails (message too old/deleted), fall back to `sendMessage`.
- Repeated `/start` re-greets but never duplicates the company notification.

### 4.3 Free-text auto-replies
- Keyword intents (case-insensitive substring match, per-language word lists in code):
  - **price** (cena/koszt/price/cost/цена/стоимость/ціна/вартість) → canned reply +
    URL button to the calculator. May include the factual minimum base price via
    `Service.objects.filter(is_active=True).aggregate(Min('base_price'))` — never invent prices.
  - **date** (termin/date/дата/коли/когда/when) → canned reply inviting to pick a date in
    the calculator or request a call (re-show contact buttons).
  - **hours** (godziny/hours/часы/години/czynne/open) → canned reply with the company
    phone +48 781 628 269 (verified in `base.html` footer). Do NOT invent opening hours.
- No intent match → default auto-reply from `SiteConfiguration` (per language).
- EVERY lead text is additionally forwarded to the company chat:
  `💬 Лид #<pk> (<name>) пишет:\n<text>\n<CRM link>` (escaped).

### 4.4 Editable copy (admin, no code changes needed)
`SiteConfiguration` gets 8 TextFields: `tg_greeting_pl/en/ru/uk`, `tg_autoreply_pl/en/ru/uk`.
Placeholder `{name}` is replaced with the lead's name. Defaults (owner-approved drafts
based on her example — she may edit them in admin later):

**Greeting**
- pl: `Dzień dobry, {name}! Tu Gold Clean — profesjonalne sprzątanie w Warszawie. Otrzymaliśmy Twoje zgłoszenie. Doprecyzuj, proszę, zakres usługi — wybierz poniżej, a przygotujemy dokładną wycenę.`
- en: `Good afternoon, {name}! This is Gold Clean — professional cleaning in Warsaw. We have received your request. Please tell us what you need cleaned — choose below and we will prepare an exact quote.`
- ru: `Добрый день, {name}! Это Gold Clean — профессиональная уборка в Варшаве. Мы получили вашу заявку. Уточните, пожалуйста, что именно нужно убрать — выберите услугу ниже, и мы подготовим точную цену.`
- uk: `Добрий день, {name}! Це Gold Clean — професійне прибирання у Варшаві. Ми отримали вашу заявку. Уточніть, будь ласка, що саме потрібно прибрати — оберіть послугу нижче, і ми підготуємо точну ціну.`

**Default auto-reply**
- pl: `Dziękujemy za wiadomość! Najszybciej pomożemy przez przyciski poniżej lub telefonicznie: +48 781 628 269. Możesz też od razu obliczyć cenę w kalkulatorze na naszej stronie.`
- en: `Thank you for your message! The fastest way is to use the buttons below or call us: +48 781 628 269. You can also calculate the price right away on our website.`
- ru: `Спасибо за сообщение! Быстрее всего поможем через кнопки ниже или по телефону: +48 781 628 269. Вы также можете сразу рассчитать цену в калькуляторе на нашем сайте.`
- uk: `Дякуємо за повідомлення! Найшвидше допоможемо через кнопки нижче або за телефоном: +48 781 628 269. Ви також можете одразу розрахувати ціну в калькуляторі на нашому сайті.`

Button labels / step texts / keyword replies: a `COPY` dict in `core/telegram_bot.py`
keyed by language (fixed UX strings, changed via code). Keep them short (button labels
≤ 30 chars where possible).

### 4.5 New env vars (owner adds, §6)
`TELEGRAM_BOT_USERNAME` (without @), `TELEGRAM_WEBHOOK_SECRET` (random),
`TG_LEAD_EMAIL_ENABLED` (default `1`; `0` disables the Instagram opt-in email).
The existing `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_IDS` are reused unchanged.

## 5. Work packages

### WP0 — Data layer: Lead + SiteConfiguration fields, migrations, admin
Files: `core/models.py`, `core/admin.py`, new migrations.
1. `Lead` new fields (all with Russian `help_text`, lazy `_()` verbose names):
   - `language` CharField(max_length=7, default='pl')
   - `tg_token` CharField(max_length=32, unique=True, default=`secrets.token_urlsafe(16)` as a callable)
   - `tg_chat_id` BigIntegerField(null=True, blank=True)
   - `tg_opted_in_at` DateTimeField(null=True, blank=True)
   - `tg_choices` JSONField(default=dict, blank=True)
   - `tg_state` CharField(max_length=20, blank=True, default='')
2. Data migration backfilling `tg_token` for existing rows (loop, `secrets.token_urlsafe(16)`,
   retry on collision; reverse = no-op). Depends on the schema migration.
3. `SiteConfiguration`: the 8 TextFields from §4.4 with the exact defaults.
4. Admin: `LeadAdmin` — new fieldset `('🤖 Telegram', {'fields': ('language', 'tg_token',
   'tg_chat_id', 'tg_opted_in_at', 'tg_choices', 'tg_state')})`, all tg fields readonly;
   add a `tg_opted_in` boolean display to `list_display`. `SiteConfigurationAdmin` —
   add a "Telegram bot" section with the 8 copy fields (check its existing fieldsets first).
5. `makemigrations core` inside compose; verify `--check --dry-run`.
Tests (add to `core/tests.py`): default token generated & unique across 50 leads;
`language` default 'pl'; `SiteConfiguration.get_solo()` has non-empty greeting defaults.
Verification: full test suite + migration check.
Commit: `feat: поля Lead и SiteConfiguration для Telegram-бота лидов`

### WP1 — Bot logic: `core/telegram_bot.py` (new file)
Pure logic + Bot API helpers, NO views yet. Every function type-annotated, Russian docstrings.
1. Helpers: `_bot_api(method: str, payload: dict) -> dict | None` (requests.post,
   timeout=10, errors logged not raised, returns parsed JSON or None);
   `send_message(chat_id: int, text: str, reply_markup: dict | None = None) -> dict | None`
   (parse_mode='HTML'); `edit_message_text(...)`, `answer_callback(callback_query_id: str)`.
   Reuse `core.telegram._esc` for user data. Token from `settings.TELEGRAM_BOT_TOKEN`;
   if empty → log warning, return None (mirrors `send_telegram`).
2. `COPY` dict (pl/en/ru/uk) for step texts/button labels/keyword replies; `KEYWORDS`
   intent map (§4.3).
3. `get_lead_by_token(token: str) -> Lead | None`.
4. `handle_start(lead: Lead, chat_id: int) -> None` (§4.2), `build_service_keyboard(lead)`,
   `handle_callback(lead, data: str, message_id: int)`, `handle_text(lead, text: str)`,
   `notify_company_funnel(lead)` (uses `core.telegram.send_telegram`).
5. Throttle helper using `caches['ratelimit']` (§2.12).
6. Blocked-bot handling: if a send fails with Telegram 403, set `tg_state='blocked'`,
   log once, stop further sends to that chat.
Tests (new `core/tests_telegram_bot.py`, mock `core.telegram_bot.requests.post` and
`core.telegram.requests.post` — NO live calls): greeting personalization + language;
service keyboard respects `is_active`/`order` and translated names; full callback chain
svc→freq→call saves `tg_choices` and notifies company exactly once; repeated /start
doesn't re-notify; keyword price/date/hours routing; unknown text → default auto-reply +
forward; throttle drops the 31st update; 403 → blocked state.
Verification: full test suite.
Commit: `feat: логика Telegram-бота лидов (приветствие, воронка, автоответы)`

### WP2 — Webhook view, URL, settings, setup command
1. `config/settings.py` (next to the TELEGRAM block): `TELEGRAM_BOT_USERNAME =
   os.environ.get('TELEGRAM_BOT_USERNAME', '')`, `TELEGRAM_WEBHOOK_SECRET =
   os.environ.get('TELEGRAM_WEBHOOK_SECRET', '')`, `TG_LEAD_EMAIL_ENABLED =
   os.environ.get('TG_LEAD_EMAIL_ENABLED', '1') == '1'`.
2. `core/views.py::telegram_webhook` — `@csrf_exempt @require_POST`; secret check
   (`hmac.compare_digest`, unset secret → 503); parse JSON; dispatch `message`
   (`/start <token>` → `handle_start`; other text → `handle_text`) and `callback_query`
   (look up lead by `tg_chat_id`, `handle_callback`, always `answer_callback`);
   unknown chat / bad token → polite one-line reply or silent drop; try/except
   `logger.exception`, always HTTP 200 for accepted updates.
3. `config/urls.py` non-i18n block: `path('telegram/webhook/', telegram_webhook,
   name='telegram_webhook')`.
4. `core/management/commands/setup_telegram_webhook.py`: reads settings; `--delete`
   flag calls deleteWebhook; otherwise setWebhook(url=`https://goldclean2026.pl/telegram/webhook/`,
   secret_token=…, allowed_updates=['message','callback_query'], drop_pending_updates=True)
   then prints getWebhookInfo. OWNER-RUN on prod only; refuse to run when DEBUG=True
   unless `--force` (protects against accidental dev calls).
Tests (Django test client, mocked bot API): wrong secret → 403; unset secret → 503;
valid `/start` → 200 + greeting send + `tg_chat_id` saved; invalid token → 200, no crash;
callback update → 200 + choice saved; non-POST → 405.
Verification: full test suite.
Commit: `feat: webhook Telegram-бота и команда setup_telegram_webhook`

### WP3 — Website opt-in: response, popup button, client email
1. New `core/outreach.py`: `build_telegram_url(lead: Lead) -> str` ('' when
   `TELEGRAM_BOT_USERNAME` unset) and `send_lead_optin_email(lead: Lead) -> None`
   (plain-text email in `lead.language` via `translation.override`, subject like the
   existing client email, body = existing thank-you text + the Telegram link line;
   `fail_silently=True`; skip when email empty/invalid).
2. `submit_lead_form`: capture `language = translation.get_language()` (fallback 'pl'
   if not in LANGUAGES); pass to `Lead.objects.create`; use `send_lead_optin_email`
   INSTEAD of the inline client `send_mail` (keep the admin email untouched); response
   becomes `{'success': True, 'lead_id': lead.pk, 'telegram_url': build_telegram_url(lead)}`.
   Keep the whole lead block inside its existing try/except (client still gets success
   if Telegram/email fails).
3. `templates/base.html`: in `#popupSuccess` add
   `<a href="#" class="popup-success-btn" id="popupTelegram" target="_blank" rel="noopener" hidden>`
   with a translatable label (source string Polish, matching existing convention:
   `{% trans "Otrzymaj odpowiedź na Telegramie" %}`); in the submit JS success branch:
   `if (result.telegram_url) { tgBtn.href = result.telegram_url; tgBtn.hidden = false; }`.
   Add the new msgid to every `locale/*/LC_MESSAGES/django.po` (verify the locale dir
   name first) with en/ru/uk translations; `compilemessages` in compose.
4. Style: reuse `.popup-success-btn`; if a second button needs spacing, add minimal CSS
   to the existing popup stylesheet (find it via the class name; do not create a new file).
Tests: response contains `lead_id` + `telegram_url` with the lead's token; `/ru/submit-lead/`
captures `language='ru'`; locmem email contains the t.me link; username unset →
`telegram_url` empty; existing rate-limit tests stay green.
Verification: full test suite + owner browser gate (§8 G1).
Commit: `feat: кнопка Telegram в success-попапе и ссылка в письме лиду`

### WP4 — Instagram leads opt-in email
1. `sync_leads.py`: after `notify_new_lead(...)`, call
   `send_lead_optin_email(Lead.objects.get(sheets_row_id=i))` inside its own try/except
   (mirror the existing Telegram error handling; never break the sync). Guard with
   `settings.TG_LEAD_EMAIL_ENABLED`.
2. Instagram leads have `language='pl'` by default (field default) — correct for the
   Polish ad audience; no change needed.
Tests: `send_lead_optin_email` respects the flag (locmem count 0 when disabled), skips
empty/invalid email, uses pl copy; sync wiring verified by reading the diff (the command
itself needs Google Sheets — do NOT call it live).
Verification: full test suite.
Commit: `feat: письмо с Telegram-ссылкой для лидов из Instagram`

### WP5 — Final verification, STATE, handoff
1. Full suite `--noinput`; `makemigrations --check --dry-run`;
   `docker compose … exec -T -e DEBUG=False web python manage.py check --deploy`
   (expect exactly the 2 known warnings W009/W021 — no NEW ones).
2. Update `STATE.md` (fold in the pending uncommitted handoff update): Done entry,
   Next = owner deploy + live gates, Open = wording approval / bot username.
3. Present §6 env lines + §7 deploy runbook to the owner; ASK the server-sync question.
Commit: `docs: STATE и итоги Telegram-бота лидов`

## 6. Owner preconditions (assistant never does these)

- **P1 — bot username:** the notification bot already exists. Get its username from
  @BotFather (or `getMe` — owner-run). Server `.env` line:
  `TELEGRAM_BOT_USERNAME=<username without @>`
- **P2 — webhook secret:** generate on any machine:
  `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`
  Server `.env` line: `TELEGRAM_WEBHOOK_SECRET=<generated value>`
- **P3 — optional kill-switch:** `TG_LEAD_EMAIL_ENABLED=1` (default; `0` disables the
  Instagram opt-in email).
- **P4 — wording:** greeting/auto-reply defaults (§4.4) are drafts from the owner's
  example; she can edit them anytime in Admin → Site Configuration → Telegram bot.
- Local `.env` does NOT need these vars (tests override settings; the webhook returns
  503 locally without a secret — expected).

## 7. Deploy runbook (OWNER-ONLY, after all packages are approved)

1. Assistant asks: "Does the server have newer unpushed changes?" — if yes: server
   commit+push first, then local `git stash → pull → pop`.
2. Owner pushes local main; on the server: `git pull`.
3. Server: `docker compose up -d --build web` → wait ~10 s for gunicorn
   (entrypoint applies migrations automatically).
4. Server: `docker compose exec web python manage.py setup_telegram_webhook`
   → must print the webhook URL with `pending_update_count: 0`.
5. Live gates (§8 G2–G4).
6. Rollback if needed: `docker compose exec web python manage.py setup_telegram_webhook --delete`
   (bot stops receiving; internal notifications keep working), or set
   `TG_LEAD_EMAIL_ENABLED=0` + restart web to stop Instagram emails.

## 8. Acceptance gates (owner, real browser / real Telegram)

- **G1 (local, after WP3):** `http://localhost:8001/pl/` → submit the pop-up form →
  success popup shows the Telegram button (local link points at the real bot username
  only if the env var is set locally; otherwise the button stays hidden — verify both).
- **G2 (prod):** submit a real lead on `https://goldclean2026.pl/pl/` → click the
  Telegram button → Start → greeting arrives in Polish with the lead's name → tap
  service → frequency → "call me" → company chat receives the structured summary.
- **G3 (prod):** type "jaka cena?" → instant price reply + calculator button; type
  gibberish → default auto-reply; both texts appear in the company chat with CRM links.
- **G4 (prod):** repeat on `/ru/` → greeting and buttons in Russian; Instagram sync
  (next cron run) → lead receives the opt-in email with the link.

## 9. Parking lot (do NOT build now)

- 📌 Two-way bridge: manager replies to a forwarded message → bot delivers to the lead.
- 📌 LLM free-text answering (costs money, hallucination risk on prices — rejected).
- 📌 SMS gateway fallback for leads without Telegram (rejected: must be free).
- 📌 Telegram Mini App (web_app button) embedding the calculator with lead prefill.
- 📌 Funnel analytics dashboard in admin (opt-in rate, completion rate).
