# STATE

Updated: 2026-12-02 (after audit step 2)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); audit-driven hardening in progress on main.

## Done (latest first, at most 8)
- Audit step 2 (WP1–WP12) in commits 674325f..HEAD: rate limits (django-ratelimit, DB-backed cache), HTTPS/HSTS/secure cookies from env, lead/calculator validation + HTML/Telegram escaping, Stripe webhook idempotency + session-scoped order access, admin dashboard real statuses, manifest static + SRI + dead lottie removed, WebP images (~5.3 MB → ~200 KB) + upload compression, JSON-LD LocalBusiness, SEO head/robots/noindex, consent-gated GTM, gunicorn gthread + DB indexes. 33 tests, all green.
- WP12: sitemap published `http://example.com` (Django sites default) — data migration `core.0015_set_site_domain` sets goldclean2026.pl; live sitemap now 24 URLs on the real domain. Missing payment_success/payment_cancel templates (post-Stripe 500) added.
- Audit step 1 (bd89544): env-based Telegram creds, dev console email, Decimal price, llms.txt routes, robots dedup, branded 404/500.
- Migration history fixed (84bdbbe): duplicate whatsapp_link AddField removed; fresh DBs linear.
- Git hygiene: CRLF phantoms via core.autocrlf=input; data_dump.json untracked.
- Local dev: `.env` now sets DEBUG=True (prod hardening and SMTP only on server); stack runs on 8001/5433 via `.qwen/tmp/compose.local-ports.yml` (Compose `!override`).

## Next
1. OWNER deploy (exact block in chat, 2026-12-02): revoke Telegram token in @BotFather → server `.env` gets TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_IDS + ALLOWED_HOSTS/CSRF_TRUSTED_ORIGINS → verify nginx X-Forwarded-Proto/For → push → server pull → `docker compose up -d --build web` → live curl + browser gates.
2. OWNER browser gates: `/pl/` (logo/hero/consent flow), calculator→order (cash + card test mode), `/admin/` dashboard, Rich Results, OG debugger, Lighthouse before/after.
3. OWNER: generate `static/images/og-image.jpg` (1200×630) from the Qwen prompt in AUDIT_STEP2_EXECUTION_PLAN.md WP9.5b; then switch og:image default (currently logo.webp).
4. After deploy (server one-off): `docker compose exec web python manage.py compress_media` to shrink existing gallery uploads.
5. Translation pass (report: pl 79 / ru 39 / uk 74 untranslated strings) — content decision.

## Open (blockers, questions, known bugs)
- Telegram token revocation + server `.env` lines are REQUIRED before deploy, else prod notifications die.
- nginx must forward X-Forwarded-Proto (SECURE_SSL_REDIRECT loop) and X-Forwarded-For (rate-limit key).
- Prod SECRET_KEY may be weak (W009) — rotate only deliberately (logs everyone out).
- HSTS preload left off (W021) by decision.
- data_dump.json history purge pending GitHub visibility check.
- Decisions D1–D6 applied with recommended defaults; owner may override.

## Decisions (why, at most 8)
- Rate limiting on DB cache alias: LocMem is per-worker, 3 workers would triple every limit.
- Stripe webhook dedupe by event id inside transaction; mail after commit so rollback can't leave sent mail.
- Order success/checkout scoped to session marker (`last_order_id`) — closes cross-visitor leak.
- Revenue month = completed only; pending tile = status 'new' (choices have no 'pending'/'confirmed').
- Images WebP; upload compression on create only (re-encode degrades JPEG); `compress_media` for old files.
- GTM loads only after cookie consent; noscript iframe removed (cannot be consent-gated).
- Static manifest hashing prod-only (DEBUG uses plain compressed storage); CDN assets pinned + SRI.
- Sitemap/canonical domain comes from django.contrib.sites, set by data migration.
- Python functions touched get type annotations (owner rule).
- Commit directly to main, never push; deploys are owner-run prepared commands.
- Never automate: live Stripe calls, real Gmail/SMTP sends, anything on the production server/DB.
