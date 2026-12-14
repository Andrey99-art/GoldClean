# STATE

Updated: 2026-12-14 22:29 (3D logo + map round committed as 43b7b56, not deployed; gate = deploy → PSI ?v=10 vs 95/2.3 s)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, at most 8)
- **43b7b56 (not deployed) — 3D logo + map round (6 files):** Blender Cinzel GOLD/CLEAN logo GLB replaces the coin (broom with 170 flexing bristles + 2 morph targets, shield + spray bottle, 18 s loop); shape-guided cleaning + aerosol mist in JS; cleaning-wipe hand-off (no black dip); town search + "Use my location", dot labels/selection ring, 8 real powiat boundaries; additional services with icons in the drawer (priced via `/calculate/`); headline restyle. Check clean, 117 tests OK.
- **73724ee (not deployed):** full-screen 3D act on `/pl/` via `templates/core/_emblem_hero.html` (medallion → Warsaw map → dip into site), order from map, mini-calculator, registered-only discounts.
- **ef83c6f:** QWEN.md rule — alias a superseded preview route in the same commit.
- **dfa17d5:** STATE.md handoff (previous round).
- **641c1cd DEPLOYED:** card manipulation — drag ±48/32 px, tilt ±8°, gyro ±6°, double-tap reset.
- **2cb2b46 DEPLOYED:** card under hero, gold CTA → #calculator-section.
- **1abf4d1 DEPLOYED:** gyro tilt on touch; logo re-keyed; header one-row nav.
- **5d30713 + 7508abc DEPLOYED:** alt globe scene; transparent keyed lynx logo.

## Metrics
- Local 2026-12-13: `manage.py check` clean; 117 tests OK; live price endpoint 289 zł → 409 zł with one extra ×2; GLB parsed for morphs/clips; mist reach simulated (avg 2.03 units).
- Prod DB restored into the local Postgres for realistic review (one-way dump; local backup `.qwen/tmp/local-backup.dump`).
- Baseline to beat after deploy: PSI mobile 95 / LCP 2.3 s, LCP = `h1.hero-title` (?v=9).
- SSL Labs A+; SecurityHeaders B (until CSP_ENFORCE).

## Next
1. Deploy 73724ee + 43b7b56: push → server pull → `docker compose restart web`; verify `/pl/` 200 and the hashed `three.module.min.js`.
2. After deploy: PSI mobile `?v=10` vs 95/2.3 s; fix regressions (mist/wipe knobs in `static/js/emblem.js`).
3. Save the Blender `LogoAct` scene, then translation pass for the new strings (pl/ru/uk).

## Open
- 2 New Year PNGs (`static/images/new-year-logo-source.png`, `new-year-scene-2027-alt.png`) left untracked — owner's call.
- Blender `LogoAct` scene unsaved in the running Blender.
- New strings (intro, town card, drawer, extras, quote) lack pl/ru/uk msgstr.
- `/3d/` tour media unlicensed/low-res; TV clip licence unclear.
- Classic homepage calculator still shows frequency pills to guests (server prices one-time).
- Owner queue: og-image.jpg; .env.bak* gitignore; CAA record; Anna fixes Meta Email; server incident 2026-12-04 cause unknown.

## Decisions (why, at most 8)
- Homepage = full-screen 3D act first (owner: ~98% order there), then dip into the kept classic site; `/emblem/` is a 302 alias so every entry ends in the real site.
- Recurring discounts registered-only: enforced server-side, not just hidden — hand-crafted `frequency=weekly` from a guest still totals one-time.
- Map towns = DB `City` rows (28, Warsaw metro) with `delivery_charge`; click → order flow preselects city via session; map coords hand-maintained in `static/js/emblem.js` (`CITY_COORDS`).
- Mini-calculator reuses `/calculate/` (seeds `order_summary`) + dojazd from `City`; services listed from active `Service` rows — client adds services in admin, nothing hard-coded.
- Hand-off: canvas `position:fixed`, foam/blade wipe clipped to the hero's real top edge (`inset(0 0 wipe% 0)` from `getBoundingClientRect`), so the black stage can never show; following section visible-by-default.
- 3D logo = Blender GLB (Cinzel letters from font metrics, broom strands with Sweep_L/R morphs, bottle), but cleaning order, bristle sweep and mist run in JS — tuning the loop needs no Blender re-export.
- Real boundaries via geoBoundaries (8 metro powiats baked into `static/js/metro-outline.js`); owner-supplied media keyed white→alpha via Pillow corner-floodfill.
- Russian comments/commits, English chat; Python type annotations; WebP on create only; CSP report-only → enforce via env.
