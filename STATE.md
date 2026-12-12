# STATE

Updated: 2026-12-13 02:03 (3D homepage round finished locally — ALL UNCOMMITTED; gate = browser walkthrough → commit → deploy → PSI ?v=10 vs 95/2.3 s)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, at most 8)
- **UNCOMMITTED 2026-12-13 — 3D homepage round (working tree, ~25 files):** full-screen gold medallion + real-Warsaw-map act on `/pl/` via shared `templates/core/_emblem_hero.html`; cinematic dip → classic hero hand-off (hero visible-by-default); full-screen chrome hide + hysteresis; self-revealing intro; town cards with DB charges; in-page mini-calculator; quick quote; `/emblem/` → 302 `/pl/`; `/3d/` POV walk-through kept; check clean, 117 tests OK.
- **UNCOMMITTED pricing rules:** recurring discounts = registered-only, enforced in `core/views.calculate_price` (2 tests); map town → order form preselect via `?city=` + session `map_city` (`orders/views.py`, 1 test).
- **dfa17d5:** STATE.md handoff (previous round).
- **641c1cd DEPLOYED:** card manipulation — drag ±48/32 px, tilt ±8°, gyro ±6°, double-tap reset.
- **2cb2b46 DEPLOYED:** card under hero, gold CTA → #calculator-section.
- **1abf4d1 DEPLOYED:** gyro tilt on touch; logo re-keyed; header one-row nav.
- **5d30713 + 7508abc DEPLOYED:** alt globe scene; transparent keyed lynx logo.
- **f0b0f1a + cb98868 DEPLOYED:** New Year 2027 refresh — snow layers + 3D globe card; 114 tests.

## Metrics
- Local: `manage.py check` clean; 117 tests OK; `/pl/`, `/3d/`, order flow 200 (curl); dip math proven in node.
- Baseline to beat after deploy: PSI mobile 95 / LCP 2.3 s, LCP = `h1.hero-title` (2026-12-12, ?v=9).
- SSL Labs A+; SecurityHeaders B (until CSP_ENFORCE).

## Next
1. Browser walkthrough of the local build (no deploy needed): `http://localhost:8001/pl/` hard reload — coin → intro lines → map → dip → classic hero; click a town → mini-calculator live price → Book; guest sees One-time only, logged-in sees 4 pills; then `/3d/`. Report any misbehaviour with F12 console text.
2. Commit the round (STATE.md + the ~25 files, or STATE.md alone — owner's call), then deploy: push → server pull → `docker compose restart web` (entrypoint re-collects static; verify hashed `three.module.min.js` and `/pl/` 200).
3. After deploy: PSI mobile `?v=10` vs 95/2.3 s; fix regressions (knobs: dip `(raw-1.05)/0.35`, intro `gcIntro` timings). Then translation pass for new strings.

## Open
- ALL 3D-round work uncommitted (see git status; ~8 modified + ~15 new files incl. `static/js/emblem.js`, `static/css/emblem.css`, `static/models/`, `static/js/vendor/`, `static/video/tv-loop.mp4`).
- `/3d/` tour media unlicensed/low-res: Alamy-watermarked `warsaw-view.jpg`, low-res painting/medallion/logo (153×159) — replace with licensed high-res before public reliance; TV clip licence unclear.
- Homepage calculator still shows frequency pills to guests (server prices them one-time) — align UI like the 3D drawer.
- New strings (intro, town card, drawer, quote form) lack pl/ru/uk msgstr.
- Owner queue: og-image.jpg; .env.bak* gitignore; CAA record; Anna fixes Meta Email; Mini App after bot stats; server incident 2026-12-04 cause unknown.

## Decisions (why, at most 8)
- Homepage = full-screen 3D act first (owner: ~98% order there), then dip into the kept classic site; `/emblem/` is a 302 alias so every entry ends in the real site.
- Recurring discounts registered-only: enforced server-side, not just hidden — hand-crafted `frequency=weekly` from a guest still totals one-time.
- Map towns = DB `City` rows (28, Warsaw metro) with `delivery_charge`; click → order flow preselects city via session; map coords hand-maintained in `static/js/emblem.js` (`CITY_COORDS`).
- Mini-calculator reuses `/calculate/` (seeds `order_summary`) + dojazd from `City`; services listed from active `Service` rows — client adds services in admin, nothing hard-coded.
- Hand-off geometry: canvas `position:fixed` (never sticky), dip + reveal driven from the scroll handler with hysteresis (`0.9/1.1`), dip gated to the embedded variant; following section visible-by-default, entrance animation-only.
- Real boundaries via geoBoundaries (Warsaw ADM2 simplified, decimated 173 pts, baked into JS); owner-supplied media keyed white→alpha via Pillow corner-floodfill.
- Russian comments/commits, English chat; Python type annotations; WebP on create only; CSP report-only → enforce via env.
