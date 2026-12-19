# STATE

Updated: 2026-12-19 21:44 (funnel + GTM/GA4/Ads round deployed through c746daf; main == origin/main; 190 tests)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning); security/SEO/perf hardening + free lead/order funnel + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, ≤8)
- **GTM/GA4/Ads live:** new container `GTM-T69CBQ63` under Anna's Google (old GTM-K7BKQ53X inaccessible) swapped in `static/js/gtm-consent.js` (c746daf); Google Tag `G-JF1FNVNLZZ` published; triggers `CE - generate_lead/purchase/begin_checkout`, DLV `value/currency/transaction_id`, GA4 Event tags published; GA4 Realtime verified `generate_lead`, `begin_checkout`, `purchase` (synthetic test-gtm-1 123.45 PLN) + test lead in Telegram; key events + GA4↔Ads link (customer 785-451-3345); Ads import shows `purchase`, waits for `generate_lead`.
- **bd45e6e + ca84cbf:** removed 3D-tour link from 3D/emblem menus (`/pl/3d/` page kept); fixed multi-line `{# #}` comment that rendered as visible text.
- **186d8cc:** 3D homepage top-left **MENU** panel (Home, Services, Pricing, Window/Kitchen Cleaning, About us, account links, languages); map picker drops to 4.3rem on phones; fixed wrong "Main navigation" translations + `Menu` msgid.
- **a6e53ed:** phone perf — touch DPR cap 1.0 / start 0.9 / adaptive 0.7, fewer particles, loop pauses on open forms (`preserveDrawingBuffer` keeps frame), no backdrop-filter over WebGL on coarse; drawer 46.3→16.4 ms, popup 41.5→16.6 ms.
- **6f47d78 + 8450975:** all funnel events now plain `dataLayer.push({event,...})`; lead submit saves DB first then isolates admin email/Telegram/opt-in email (`notify_website_lead` returns results); 500 only if all channels fail.
- **6313eaa:** 3D hero secondary **ZŁÓŻ ZAMÓWIENIE** under "Oblicz moją cenę" opens lead popup; tracks `hero_order_click`.
- **2646e7d + 15eb800:** Consent Mode v2 + CSP Ads/GA4 hosts (report-only); JSON-LD post-renovation 16 zł/m² + `areaServed`; page OG/Twitter; sitemap 36 URLs; UTM/gclid on Lead/Order (core 0023, orders 0018); purchase unlocalized + card payment-success + popup/3D/form coverage + per-order dedupe.
- **924a6ad + 12e128c:** post-renovation shows per-m² rate, links to calculator; decimal sqm (`DecimalField(7,2)`, orders 0017); hero gold CTA opens price drawer + geolocation (classic calc fixed in 38b84f4).

## Metrics
- 190/190 tests; `check` clean; phone headless 390×844 DPR3: canvas 585×1266→351×759, idle 51.1→25.7 ms, drawer 46.3→16.4 ms, popup 41.5→16.6 ms.
- GA4 Realtime: `generate_lead`, `begin_checkout`, `purchase` seen; real popup lead arrived in Telegram; GTM tags published.
- PSI mobile baseline 95 / LCP 2.3 s — recheck pending after perf commits (pagespeed.web.dev).

## Next
1. Google Ads: fix red payment warning («Устранить проблему» — no valid payment method); finish importing `purchase` (category Purchase, Primary); retry `generate_lead` in Goals → Conversions → Import → GA4 after key-event sync; verify billing/campaign.
2. `CSP_ENFORCE=True` in server `.env` + `docker compose restart web`; watch `/csp-report/` a day; confirm 3D map + GTM/GA4/Ads load with no violations.
3. PSI mobile recheck vs 95 / LCP 2.3 s + iPhone Safari smoke (cookie Accept → GTM, geolocation, popup lead, order).

## Open
- Uncommitted: none; `main == origin/main` `c746daf`; only 2 old New Year source PNGs untracked.
- Ads import still lacks `generate_lead` (GA4 sync delay); Ads payment method invalid; synthetic `purchase` (`test-gtm-1`, 123.45 PLN) in GA4 data — annotate/filter; real production purchase not yet verified.
- Legacy: 58 pre-fix orders unlinked, 12 duplicate emails, canceled paid orders refunded manually in Stripe; `/pl/3d/` media licence unclear (unlinked but still in sitemap); legacy owner queue (`.env.bak*`, CAA, Anna Meta email).
- Deepsearch P1 not done: checkout field reduction, trust/social proof, dedicated ad landing pages; 3D-first vs flat hero A/B open.

## Decisions
- GTM/GA4/Ads under Anna's Google: GTM `GTM-T69CBQ63`, GA4 stream `G-JF1FNVNLZZ` (Gold Clean Website), Ads customer 785-451-3345.
- Funnel events are plain `dataLayer.push({event,...})`; Consent Mode v2 default denied; GTM loads only after cookie Accept.
- Keep 3D homepage: compact Menu in top-left, mobile picker below it; 3D tour unlinked from menus (page kept); phone perf policy above.
- Lead capture never loses a lead: DB row first, then independent best-effort admin email, Telegram, client confirmation.
- Russian comments/commits, English chat; type annotations; owner pushes/restarts; CSP stays report-only until Next #2.
