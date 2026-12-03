# STATE

Updated: 2026-12-03 (Telegram lead bot built: WP0–WP4, not yet deployed)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot on main, deployed by the owner (push → server pull → compose).

## Done (latest first, at most 8)
- **Lead bot `542d938..c4a9fb9`** (77 tests green, NOT deployed): `Lead.language/tg_*` + token backfill (0016–0018); bot copy in `SiteConfiguration` (admin-editable, pl/en/ru/uk); `core/telegram_bot.py` — opt-in deep link, funnel услуги→частота→контакт, calculator URL button, keyword auto-replies (price/date/hours), forward to company chat, blocked-bot marking, 30/min throttle; webhook `POST /telegram/webhook/` (secret header, always-200); `setup_telegram_webhook` command (refuses DEBUG without --force); popup TG button + `lead_id`/`telegram_url` in form response; confirmation email with link (website + Instagram via `TG_LEAD_EMAIL_ENABLED`). Plan: `TELEGRAM_LEAD_BOT_PLAN.md`.
- `16ec955` a11y: aria-label чекбоксов, тёмный текст на золотых CTA, зоны нажатия карусели, порядок заголовков. Deployed (origin/main = prod до бота).
- `9a2f789` robots без Llms-Txt, llms.txt как Markdown, CSP для шрифтов Google, aria-label, квадратная иконка дома.
- `b9a916d` один `<link>` Google Fonts вместо @import; `5ac6d37` page-scoped flatpickr/glightbox/swiper/tsparticles.
- `99cb8b5` + `6088dfa` WebP для иконок/загрузок, preload hero (media 3 466 KB → ~1 MB).
- Audit step 2 (`674325f..f77b76c`, deployed): rate limits, env-секреты, validation/escaping, webhook dedupe, SRI, JSON-LD, robots/consent-gated GTM, sitemap на реальном домене.

## Metrics
- PageSpeed mobile: Performance **72**, LCP **7.9 s** (элемент LCP не идентифицирован), FCP ~2.2 s, CLS 0; desktop 80.
- Homepage media ~1 MB; SSL Labs **A+**; SecurityHeaders **B** (до включения CSP_ENFORCE).

## Next
1. **OWNER — deploy бота:** серверный `.env` += `TELEGRAM_BOT_USERNAME=<без @>`, `TELEGRAM_WEBHOOK_SECRET=<python3 -c "import secrets; print(secrets.token_urlsafe(32))">` → push → pull → `docker compose up -d --build web` → `docker compose exec web python manage.py setup_telegram_webhook` → живые ворота: заявка на `/pl/` → кнопка TG → Start → воронка → итог в рабочем чате; текст «jaka cena?» → автоответ + калькулятор; `/ru/` → по-русски. Откат: `setup_telegram_webhook --delete` или `TG_LEAD_EMAIL_ENABLED=0`.
2. Re-scan PageSpeed mobile `?v=8` (теперь после бота): Accessibility > 84, Agentic 3/3, BP 100; снять **LCP breakdown** для последнего рывка LCP.
3. CSP: при чистом `docker compose logs web | grep 'CSP violation'` → `CSP_ENFORCE=True` в серверном `.env` → SecurityHeaders A.
4. DNS: `CAA 0 issue "letsencrypt.org"`; решение по HSTS preload (выключено осознанно).
5. OWNER: `static/images/og-image.jpg` (1200×630, промпт в AUDIT_STEP2 WP9.5b) → дефолт og_image.
6. Переводческий проход: непереведённые msgstr выросли (новые поля бота) — pl/ru/uk.
7. Housekeeping: `.env.bak*` в `.gitignore`; старые `.jpeg`/`.png` в media/ и static/images.

## Open (blockers, questions, known bugs)
- **Бот не задеплоен**: на сервере нет `TELEGRAM_BOT_USERNAME`/`TELEGRAM_WEBHOOK_SECRET`; тексты бота (приветствие/автоответ) — черновики, финальные формулировки утверждаются владельцем в админке (Site Configuration → Telegram-бот лидов).
- Владелец утверждает тёмный текст на золотых CTA (визуальный гейт `16ec955`).
- LCP-элемент не идентифицирован (PSI breakdown не снят); CSP report-only; Hardenize: нет CAA/DNSSEC, SPF/DMARC (домен почту не шлёт).
- `makemessages` локально требует `--ignore=./venv --ignore=./venv/*` (в дереве непtracked Windows-venv); `compilemessages` заходит в venv — безвредно.
- Серверные `.env.bak.2026-12-01` и nginx `goldclean.bak.*` существуют (вне git).

## Decisions (why, at most 8)
- Owner deploys: assistant commits only; push/pull/restart run by the owner.
- Бот лидов — **opt-in** (deep-link): бот не может писать на телефон первым; SMS-шлюз и userbot отклонены (деньги/бан), LLM — цена и галлюцинации. Полный заказ живёт в калькуляторе сайта, в чате только квалификация.
- Язык лида = язык страницы заявки (Instagram → pl); тексты бота редактируются в `SiteConfiguration` без кода.
- Уведомление о пройденной воронке — один раз на лида (guard по `tg_state`); пересланный чат не перепривязывается (анти-пересылка токена).
- Rate limits на DB cache alias; webhook отвечает Telegram всегда 200 (иначе ретраи); секрет в заголовке `hmac.compare_digest`.
- Images: WebP on create only; `compress_media` для старых; manifest hashing prod-only; SRI на CDN.
- CSP report-only first, enforce via env после чистых логов.
- Python functions touched get type annotations (owner rule); comments and commit messages in Russian, chat in English.
