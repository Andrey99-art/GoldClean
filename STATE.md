# STATE

Updated: 2026-12-19 (pre-prod readiness round complete; 42 uncommitted entries on main; next = owner commit → deploy)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, at most 8)
- **Working tree, uncommitted on main — pre-prod readiness 2026-12-18/19:** auth rebuild (real-name username, unique email, Web Crypto generator, email-or-name login, safe `next`), premium gold toasts, 3D My Orders page (`emblem-ambient.js`), order form redesign (ivory tiles, 08:00–20:00 time chips, gold flatpickr), Blender payment icons, comment-leak fix, `safe_referer`, schedule validation server-side (`CleaningScheduleValidationMixin`), order↔account linkage (`order.user`), paid-edit block, Stripe webhook amount check, CSP `wasm-unsafe-eval`, 3D calc drawer persistence; 176 tests OK; reports `pre-prod-readiness-2026-12-18.md`, `architecture-2026-12-19.md`.
- **4df24b5:** sync_leads loud failure — header-mapped columns, hash dedupe, Telegram ⚠️/⏰ heartbeat.
- **3533e21:** STATE handoff (3D logo/map round).
- **43b7b56 (not deployed):** 3D logo GLB + Warsaw map round.
- **73724ee (not deployed):** full-screen 3D act on `/pl/`, order from map, mini-calculator.
- **ef83c6f:** QWEN.md preview-route alias rule.
- **641c1cd / 2cb2b46 / 1abf4d1 DEPLOYED:** card manipulation, card under hero, gyro tilt.

## Metrics
- 2026-12-19: 176/176 tests (7 suites); executed attack matrix (crafted schedule POSTs blocked, spoofed Referer falls back, HMAC-signed webhook amount cases); desktop + phone 390×844 headless journeys green, 0 console errors.
- Baseline to beat after deploy: PSI mobile 95 / LCP 2.3 s.
- SSL Labs A+; SecurityHeaders B (CSP report-only; enforcement now safe — wasm fix in).

## Next
1. Owner: review, commit the working tree, push → server pull → `docker compose restart web`; verify `/pl/` 200.
2. After deploy: `CSP_ENFORCE=True` on the server (watch `/csp-report/` a day); PSI mobile vs 95/2.3 s.
3. Server `.env` checklist (report §5): DEBUG=False, hosts, TRUSTED_PROXY_NETWORKS, ADMIN_URL_PATH; iOS Safari phone check.

## Open
- 2 New Year PNGs untracked; Blender `LogoAct` scene unsaved; MCP addon 2.3 vs 2.9.
- 58 pre-fix orders unlinked to accounts (no backfill); email uniqueness form-level (12 historical dupes).
- Cancelled PAID orders: refund is a manual Stripe-dashboard action.
- `/3d/` tour media unlicensed/low-res; TV clip licence unclear.
- Owner queue: og-image.jpg; .env.bak* gitignore; CAA record; Anna fixes Meta Email; 2026-12-04 incident cause unknown.

## Decisions
- Homepage = full-screen 3D act first, classic site behind; `/emblem/` 302 alias.
- Server decides: session `order_summary` carries the price; UI rules (past-date, 08:00–20:00, 30-min step) re-enforced in `CleaningScheduleValidationMixin`; paid orders locked; webhook requires `amount_total == total`.
- Order↔account: `order.user` set at creation for authenticated users; penalty on `Profile` (50 zł within 24 h, consumed once by next order).
- Calc drawer: scroll-away transient close restores step+values on return; explicit close stays closed.
- Order form style: light ivory tiles + gold flatpickr + Booksy time chips (black tiles rejected).
- 3D logo = Blender GLB, loop/mist in JS; real powiat boundaries baked into `metro-outline.js`.
- Russian comments/commits, English chat; type annotations; WebP on create only; CSP report-only → env-enforced.
