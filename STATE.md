# STATE

Updated: 2026-12-19 (readiness round DEPLOYED + verified: 22d66f9 + hotfixes 249b546/25a4046; live 3D boots, 0 errors)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning); security/SEO/perf hardening + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, ≤8)
- **Deployed 2026-12-19:** 22d66f9 + 249b546 (place-marker.glb) + 25a4046 (meshopt decoder). Live /pl/ 200; headless is-live true, canvas on, fallback hidden, 0 console errors; sync ⏰ heartbeat telegram OK (518 rows).
- **22d66f9:** readiness round — auth rebuild (real-name, unique email, Web Crypto, safe next), gold toasts, 3D My Orders, order form (ivory tiles, 08:00–20:00 chips, gold flatpickr), schedule-validation mixin, order.user linkage, paid-edit block, Stripe amount check, CSP wasm-unsafe-eval, 3D boot-veil + eased transitions + cabinet (act 1 only) + origin-locked language; 176 tests.
- **4df24b5:** sync_leads loud failure — header-mapped columns, hash dedupe, Telegram ⚠️/ heartbeat.
- **43b7b56 / 73724ee (deployed):** 3D logo GLB + Warsaw map; full-screen act on /pl/, order from map, mini-calculator.
- **641c1cd / 2cb2b46 / 1abf4d1 (deployed):** card manipulation, card under hero, gyro tilt.

## Metrics
- 176/176 tests; executed attack matrix; desktop + phone 390×844 headless green, 0 errors.
- PSI mobile baseline 95 / LCP 2.3 s — recheck post-deploy (anonymous API quota exhausted; use pagespeed.web.dev).
- SSL Labs A+; SecurityHeaders B (CSP report-only; enforcement safe — wasm fix in).

## Next
1. `CSP_ENFORCE=True` in server .env + `docker compose restart web`; watch /csp-report/ a day; confirm map loads, no CSP violation.
2. PSI mobile vs 95/2.3 s (pagespeed.web.dev, /pl/).
3. iOS Safari phone check; server .env checklist (DEBUG=False, hosts, TRUSTED_PROXY_NETWORKS, ADMIN_URL_PATH).

## Open
- 2 New Year source PNGs untracked; Blender LogoAct unsaved; MCP addon 2.3 vs 2.9.
- 58 pre-fix orders unlinked (no backfill); email uniqueness form-level (12 dupes).
- Cancelled PAID orders: refund manual in Stripe dashboard.
- /3d/ tour media unlicensed/low-res; TV clip licence unclear.
- Owner queue: og-image.jpg; .env.bak* gitignore; CAA record; Anna Meta Email; 12-04 incident cause unknown.

## Decisions
- Homepage = full-screen 3D act first, classic behind; /emblem/ 302 alias.
- Server decides: session order_summary carries price; UI rules re-enforced in mixin; paid locked; webhook amount_total == total.
- order.user set at creation (authenticated); penalty on Profile (50 zł/24 h, consumed once).
- Calc drawer: scroll-away transient close restores step+values; explicit close stays closed.
- Order form: light ivory tiles + gold flatpickr + Booksy chips (black rejected).
- 3D logo = Blender GLB, loop/mist in JS; real powiat boundaries in metro-outline.js.
- Russian comments/commits, English chat; type annotations; WebP on create only; CSP report-only → env-enforced.
