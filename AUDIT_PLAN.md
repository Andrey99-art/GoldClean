# Gold Clean — website audit plan (security · SEO · performance)

Prepared 2026-11-28 from repo evidence at HEAD `342b50f` (+ server commit `cabbfd3`).
Every finding below cites the file it came from. Items marked **[verify]** need a live
check (server config or browser) before fixing. Execution order and model routing in §4.

---

## Status 2026-12-02 — step 2 executed

WP1–WP12 of `AUDIT_STEP2_EXECUTION_PLAN.md` implemented in commits `674325f..HEAD`;
suite 33 tests green. Closed: 0.3–0.4, S1–S7, S11–S12, E1 (interim `logo.webp` until
`og-image.jpg` arrives), E2–E7, E9, P1–P3, P5–P7. Deferred by decision: S9, P4, P9,
HSTS preload (W021), mass translation. Also fixed en route: missing payment templates
(post-Stripe 500), sitemap on `example.com` (sites data migration), ignored
`redirect(code=303)`, dead lottie script, robots language prefixes, admin status mismatch.
Open owner actions: Telegram token revoke + prod `.env`, nginx headers, push/deploy,
`og-image.jpg`, `compress_media` on server.

---

## 0. Hygiene & baseline (do first, unblocks everything)

| # | Action | Evidence / reason |
|---|--------|-------------------|
| 0.1 | Discard the 122 CRLF-phantom diffs: commit the 2 real edits (`QWEN.md`, `.qwen/model-routing.json`), then `git checkout -- .`, then `git config core.autocrlf input` | `git diff --ignore-cr-at-eol --numstat HEAD` shows ONLY those 2 files; repo config is Windows-authored (`ignorecase=true`, no autocrlf), server writes LF |
| 0.2 | Untrack `data_dump.json` (customer PII in git): `git rm --cached data_dump.json` + ignore line. Check GitHub repo visibility; if public, treat PII as exposed (history purge = owner decision) | tracked file, architect report §risks |
| 0.3 | Baseline numbers: `docker compose up -d`; `curl -sI http://localhost:8000/pl/` (headers); owner runs Lighthouse (mobile) on `/pl/` and `/pl/order/` and saves scores | needed to prove perf wins later |
| 0.4 | `docker compose exec web python manage.py check --deploy` — record every warning as a ticket | settings.py has no SECURE_* beyond proxy header |

## 1. Security

| # | Finding | Evidence | Fix | Verify |
|---|---------|----------|-----|--------|
| S1 | **Telegram bot token hardcoded AND in GitHub history** | `config/settings.py` `TELEGRAM_BOT_TOKEN = '8709…'` | revoke in @BotFather (`/revoke`), new token → `.env`, read via `os.environ`; same for `TELEGRAM_CHAT_IDS` | grep settings.py for literals = empty; bot responds with new token |
| S2 | **No rate limiting anywhere** (login, register, lead form, calculator, webhook) | grep ratelimit/throttle across apps = 0 hits | `django-ratelimit` on POST endpoints (login 5/min/IP, lead 3/min/IP, calculator 30/min/IP); webhook exempt (Stripe retries) | loop of 10 curl POSTs → 429 after limit |
| S3 | Missing transport/cookie hardening: no `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_REFERRER_POLICY` | settings.py grep: only `SECURE_PROXY_SSL_HEADER` | add all five (HSTS 31536000 + includeSubDomains only after HTTPS confirmed stable); keep proxy header | `check --deploy` clean; `curl -sI https://goldclean2026.pl` shows HSTS + secure cookies |
| S4 | Over-broad trust: `CSRF_TRUSTED_ORIGINS` includes `http://217.154.149.215`, `*.ngrok-free.app`, `*.loca.lt`; `ALLOWED_HOSTS` includes raw IP + ngrok wildcard | settings.py lines 15–35 | production values from env (domain + www only); tunnel/IP entries only when `DEBUG` | deploy check + CSRF test from foreign origin fails |
| S5 | PII dump tracked in git (see 0.2); `credentials.json` lives on server disk (now gitignored — keep it that way) | server `git status` 2026-11-27 | 0.2; never commit secrets; rotate anything that was public | `git ls-files | grep -E 'dump|credentials'` empty |
| S6 | `EMAIL_BACKEND` = SMTP in **all** environments → dev/test runs can send real customer mail | settings.py mail block | `console` backend when `DEBUG`, SMTP only in prod | dev order flow prints mail to console |
| S7 | Unpinned third-party JS/CSS, no SRI: `unpkg …lottie-player@latest` (parser-blocking, sits between `</head>` and `<body>`), flatpickr/glightbox/swiper without versions | templates/base.html head | pin exact versions + `integrity` hashes, or self-host via static/; move lottie to end of body with `defer` | page loads with CDN blocked (offline test) except intended deps |
| S8 | Stripe webhook signature IS verified (`construct_event`) — good. **[verify]** `csrf_exempt`, idempotency on duplicate events, non-200 on bad signature | orders/views.py:437–469 | add event-id dedupe (store processed ids), return 400 on signature error | `stripe listen --forward-to` in TEST mode + replayed event → single order update |
| S9 | Admin at default `/admin/`; calendar API is staff-only (good) but returns customer phones in JSON | config/urls.py | optional: move admin path via env; keep staff gate; log admin logins | unauthenticated `/admin/calendar/api/` → redirect/403 |
| S10 | **[verify]** `/media/` served only when `DEBUG` (urls.py tail). How does production serve gallery uploads? nginx outside compose? | config/urls.py, docker-compose.yml | document/confirm prod media path; if Django-served, add staff/public distinction + caching | owner: `curl -sI https://goldclean2026.pl/media/gallery/...` |
| S11 | `VACUUM_CLEANER_PRICE = 28.00` float violates repo Decimal rule | settings.py | `Decimal("28.00")` | calculator tests pass |
| S12 | Admin dashboard swallows all exceptions → silent zeros | config/urls.py `except Exception` | `logger.exception(...)` before fallback | broken query shows in logs, not silent |

## 2. SEO

| # | Finding | Evidence | Fix | Verify |
|---|---------|----------|-----|--------|
| E1 | **og:image 404**: points to `static/images/favicon.png` which does not exist | base.html og:image; `ls static/images` | proper 1200×630 OG image (owner generates via Qwen Image — prompt supplied separately); update block default | Facebook/LinkedIn debugger shows image |
| E2 | **No JSON-LD structured data at all** (grep `ld+json` in templates = 0) | templates/ | LocalBusiness (Warsaw, geo, openingHours, priceRange) + Service offers; prices with `\|unlocalize` | Google Rich Results Test passes |
| E3 | Two divergent robots.txt: live one = `templates/robots.txt` (route in urls.py); `static/robots.txt` is dead but carries the `Llms-Txt` directive and differs on `/order/` | config/urls.py robots route; both files | single source of truth; merge directives; delete dead copy | `curl /robots.txt` matches intent |
| E4 | **`/llms.txt` and `/llms-full.txt` are 404** — files exist only under `/static/…`, no route | grep llms in urls = 0 | add routes (TemplateView/static serve) at root paths | `curl -sI /llms.txt` = 200 |
| E5 | `static/sitemap.xml` stale dead duplicate of live Django sitemap | static/ vs core/sitemaps.py | delete static copy; keep Django sitemap (i18n=True, 6 views × 4 langs); enable Service sitemap if detail pages exist | `/sitemap.xml` lists 24 URLs, all 200 |
| E6 | hreflang lacks `x-default`; verify `slice:'3:'` logic on every i18n page | base.html hreflang loop | add `x-default` → `/pl/`; spot-check 4 langs × 3 pages | Search Console hreflang report no errors |
| E7 | Per-page title/meta uniqueness + translation completeness unknown | templates/*, locale/*.po | audit: every page overrides title+meta_description; `content-i18n` reports fuzzy/untranslated per locale | grep blocks per template; po counts |
| E8 | Canonical hardcodes domain, ignores query strings/pagination | base.html canonical | normalize (strip tracking params); paginated lists get rel prev/next or self-canonical per page | view-source on reviews page 2 |
| E9 | **No cookie-consent banner** while GTM fires immediately (EU/RODO exposure) | base.html GTM head snippet | consent gate before GTM load (owner decides UX); document in privacy page | GTM network request absent before consent |
| E10 | **[verify]** custom 404/500 templates exist? | templates/ | add branded 404/500 with noindex | curl bad URL renders branded page |

## 3. Performance

| # | Finding | Evidence | Fix | Verify |
|---|---------|----------|-----|--------|
| P1 | **logo-new-year.png = 2.97 MB**, kitchen_main.png = 1.8 MB, hero-banner.png = 293 KB — PNGs on every page | `ls -laS static/images` | convert to WebP (+AVIF optional), resize to display size; keep PNG fallback only if needed | Lighthouse image audit; total page weight drop |
| P2 | 7 render-blocking CDN stylesheets + blocking lottie `<script>` before `<body>` | base.html | `defer`/move scripts; preload only critical CSS; self-host bootstrap subset or keep CDN with preconnect | Lighthouse LCP/FCP before vs after |
| P3 | `CompressedStaticFilesStorage` → no content hashes, short cache TTL | settings.py STATICFILES_STORAGE | `CompressedManifestStaticFilesStorage` (hashed names, immutable caching) | `curl -sI` static asset: `Cache-Control: max-age=31536000, immutable` |
| P4 | Context processors (`site_settings`, `promo_banner`) query solo config per request | settings.py TEMPLATES | confirm django-solo cache hit (LocMem per worker is fine); add `cache_page` on sitemap/about if measurable | django-debug-toolbar or timing log in dev |
| P5 | gunicorn 3 sync workers; Stripe/Gmail calls block a worker | entrypoint.sh | `--worker-class gthread --threads 4` (or more workers) after load test | ab/wrk simple load test, no 502s |
| P6 | Gallery uploads stored as-is (no resize/compression) | gallery/models.py ImageFields | Pillow downscale to max 1600px + WebP on save | new upload file size sane |
| P7 | **[verify]** DB indexes for hot filters: Order(cleaning_date, status), Lead(status, created_at) | orders/models.py, core/models.py | add Meta indexes + migration if missing | `\d orders_order` in dbshell shows indexes |
| P8 | **[verify]** APScheduler start location: not in any AppConfig.ready(); if started per gunicorn worker, jobs run 3× | grep BackgroundScheduler repo-wide | single-owner guard (env flag or DB lock) | sync_leads log shows one execution per tick |
| P9 | bootstrap-icons full icon font + 6 CDN CSS files | base.html | subset icons actually used (SVG sprite) — optional, after P1–P3 | font download size in devtools |

## 4. Execution order, routing, gates

1. **Inline (this session, subscription model — zero quota):** 0.1, 0.2, S1, S6, S11, S12, E3, E4, E5, E10. Small, script-verifiable.
2. **intern → beam-free (free):** boilerplate for E2 JSON-LD skeleton, E6 x-default, P9 icon inventory.
3. **build → glm-5.3:** S2 rate limits, S3/S4 settings hardening, S7 pinning/SRI, P3 manifest storage, P6 upload resize, E2 final JSON-LD, E9 consent gate.
4. **audit → claude-haiku-5-5 (budget 15):** diff review of each unit before commit.
5. **Owner browser gates (mandatory for visual/SEO):** Lighthouse before/after, OG debugger, Rich Results Test, consent-banner look, `/pl/` + `/pl/order/` mobile pass. Name URLs in every report.
6. Per unit: `manage.py check` + `manage.py test <apps>` + owner gate (visual) → commit on main → **never auto-push**. Server deploy only via owner-run prepared commands.
7. Image assets (E1 OG image): owner generates from a supplied Qwen Image prompt; assistant only references paths and checks dimensions/weight via metadata.

## Appendix — verification commands

```bash
docker compose exec web python manage.py check --deploy
docker compose exec web python manage.py test
curl -sI http://localhost:8000/pl/ | grep -iE 'cache-control|strict-transport|set-cookie'
curl -s http://localhost:8000/robots.txt
curl -sI http://localhost:8000/llms.txt
npx --yes hint .            # webhint: scans DIRECTORY (local connector rejects URLs); clean run prints nothing — check hint-report/
```
