# STATE

Updated: 2026-12-22 (round: chemical-cleaning variants, window card, Animals modifier, icons; 1 local commit unpushed; 221 tests)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning); security/SEO/perf hardening + free lead/order funnel + opt-in Telegram lead bot; owner deploys (push → server pull → migrate/collectstatic → compose restart).

## Done (latest first, ≤8)
- **87d2317:** «Mycie okien» card in both calculators (leaf counter min 5, the 6-image counting guide from window-cleaning, extras step skipped); «Zwierzęta w domu» +30 zł modifier (admin-editable) and all three modifiers visible in the 3D drawer; chemical icons brighter/bigger; paw icon; summary hide-timer fix.
- **b954d6a:** the 7 medallion WebPs travel in git (`static/images/chemical_icons/`); migration 0022 copies them into media and links them at migrate time.
- **1b73270:** «Pranie chemiczne» with Anna's 12 variants in both calculators (piece steppers, carpet decimal m²); empty cart rejected server-side with a grey-button reason; stale total on rejected calc fixed; matched-pair migrations 0021/0022.
- **d395530:** header New Year logo without «2027».
- **5c3c1dd + c739238:** Anna-approved content + whole-zł prices, one `fmtPLN`, service order, matched-pair data migrations.
- **98f1ccd:** calculator right after the hero; lynx globe below; 3D dissolve window 0.8 → 0.5.
- **3106d75:** cleaning-type choice first as large cards; auto price on open; grey-button reason; `is_active` filter.
- **1e5b75c:** duration-aware automatic slot blocking; server re-checks on submit.

## Metrics
- 221/221 tests; `check` and `makemigrations --check` clean; headless Chrome 33/33 (variants, windows, modifiers, phone 390px without overflow), repeated runs stable.
- Owner verified the previous push on the public URL (icons, prices, ordering).
- PSI mobile baseline 95 / LCP 2.3 s — recheck pending (pagespeed.web.dev).

## Next
1. Owner: push 87d2317; server pull → `migrate` → `collectstatic --noinput` → `docker compose restart web`; check the public URL (window card, animals, icons).
2. Google Ads: fix the red payment warning; finish `purchase` import (Primary); retry `generate_lead` after the GA4 key-event sync.
3. `CSP_ENFORCE=True` + restart, watch `/csp-report/` a day; then PSI mobile recheck and iPhone Safari smoke.

## Open
- `main` 1 commit ahead of origin (87d2317); 2 old New Year source PNGs untracked.
- Ads import lacks `generate_lead`; payment method invalid; synthetic `purchase` (`test-gtm-1`) in GA4; real prod purchase unverified.
- Legacy: 58 pre-fix orders unlinked, 12 duplicate emails, canceled paid orders refunded manually; `/pl/3d/` media licence; `.env.bak*`, CAA, Anna Meta email.
- Deferred: `llms-full.txt` extras table stale; deepsearch P1; 3D-first vs flat hero A/B; carpet variant duration flat 60 min (admin-editable).

## Decisions
- Animals = fixed surcharge (+30 zł default) in Site configuration; modifiers shown in both calculators; window orders have none.
- Chemical variants are AdditionalService rows with `parent_service`; Anna edits prices/durations/icons in admin.
- Icons: owner-generated Qwen Image medallions; shipped via git static + migration copy, media stays untracked.
- Anna's order: Standard → General → Post-renovation → Kitchen → Windows → Pranie chemiczne → Organizing last.
- One price format: whole zł, fractions with a comma, never a dot; the year is out of the logo, domain/Telegram stay «2026».
- Slots blocked automatically by duration; GTM `GTM-T69CBQ63`, GA4 `G-JF1FNVNLZZ`, Ads 785-451-3345 under Anna's Google.
- Keep the 3D homepage with compact Menu; lead capture never loses a lead; Russian comments/commits, English chat; owner pushes/restarts; CSP report-only until Next #3.