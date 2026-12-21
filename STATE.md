# STATE

Updated: 2026-12-21 16:55 (round: tablet/phone/funnel fixes, Anna content, whole-zł prices, logo year; 9 local commits unpushed; 204 tests)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning); security/SEO/perf hardening + free lead/order funnel + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, ≤8)
- **d395530:** header New Year logo without «2027» (the 3D GLB verified to contain no year).
- **5c3c1dd + c739238:** Anna-approved content + whole-zł price display: 219,99→220 everywhere, one `fmtPLN` (integers plain, fractions with a comma), service order Standard→…→Organizing last, Mysiadło typo, duplicate reviews hidden, neutral order-page copy, footer without «, Inc», Swiper loop only above 3 slides; the four data migrations are matched-pair and pull-safe.
- **98f1ccd:** calculator section right after the hero, the lynx globe moved below; 3D dissolve window tightened (wipe 0.8 → 0.5).
- **3106d75:** cleaning-type choice first as large cards (drawer + classic calculator), auto price on open, visible reason on the grey order button, `is_active` service filter.
- **7a4af2a:** phone hero photo band under H1 + CTA (`hero-apartment.webp`, 33 KB), logo fit 0.40·vh + lift, cookie banner on top ≤768px.
- **1e5b75c:** duration-aware automatic slot blocking (`/order/slots/`, chips grey out, the server re-checks on submit); account/UTM translation backlog done.
- **d6875bd:** tablet 3D-calculator bugs from Anna's video — drawer closes via IntersectionObserver, 44px stepper targets, one 768px breakpoint; sticky footer removed (in Chrome's translated panel it overlapped the counters and ate taps).
- **GTM/GA4/Ads live:** `GTM-T69CBQ63` (c746daf), GA4 `G-JF1FNVNLZZ`, key events + Ads link (customer 785-451-3345); the import shows `purchase` and waits for `generate_lead`.

## Metrics
- 204/204 tests; `check` clean; headless Chrome pass on /pl/, /pl/services/, /pl/pricing/, /pl/kitchen-cleaning/ and /en/ with no dot-decimal prices, no «zl» typo and no JS errors.
- GA4 Realtime: `generate_lead`, `begin_checkout`, `purchase` seen; a real popup lead arrived in Telegram.
- PSI mobile baseline 95 / LCP 2.3 s — recheck pending after this round (pagespeed.web.dev).

## Next
1. Owner: push the 9 local commits, pull on the server, `docker compose restart web` and check the migrations applied.
2. Google Ads: fix the red payment warning; finish importing `purchase` (Primary); retry `generate_lead` after the GA4 key-event sync; verify billing/campaign.
3. `CSP_ENFORCE=True` in the server `.env` + restart, watch `/csp-report/` a day; then the PSI mobile recheck and iPhone Safari smoke (cookie Accept → GTM, geolocation, popup lead, order).

## Open
- Uncommitted: none; `main` is 9 commits ahead of `origin/main` (push pending); 2 old New Year source PNGs untracked.
- Ads import still lacks `generate_lead`; the Ads payment method is invalid; a synthetic `purchase` (`test-gtm-1`, 123.45 PLN) sits in GA4 data; a real production purchase is not yet verified.
- Legacy: 58 pre-fix orders unlinked, 12 duplicate emails, canceled paid orders refunded manually in Stripe; `/pl/3d/` media licence unclear; legacy owner queue (`.env.bak*`, CAA, Anna Meta email).
- Deferred: the extra-services table is stale in `llms-full.txt`; deepsearch P1 (checkout field reduction, trust, ad landing pages); 3D-first vs flat hero A/B open.

## Decisions
- The year is out of the logo; the domain and Telegram stay «2026».
- One price format site-wide: whole zł without kopecks, fractions with a comma, never a dot.
- Anna's service order: Standard → General → Post-renovation → Kitchen → Windows → Organizing last.
- Booking slots are blocked automatically by duration; Anna no longer confirms each slot by hand.
- GTM/GA4/Ads under Anna's Google: GTM `GTM-T69CBQ63`, GA4 `G-JF1FNVNLZZ`, Ads customer 785-451-3345.
- Keep the 3D homepage with a compact Menu; lead capture never loses a lead (DB row first, then best-effort channels).
- Russian comments/commits, English chat; type annotations; owner pushes/restarts; CSP stays report-only until Next #3.
