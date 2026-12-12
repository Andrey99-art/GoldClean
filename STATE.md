# STATE

Updated: 2026-12-05 19:54 (New Year 2027 round live: layered snow, lynx logo, 3D card under hero with CTA and full manipulation; queue = PSI ?v=9, CSP, translations)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); security, SEO and performance hardening + opt-in Telegram lead bot; owner deploys (push → server pull → compose restart).

## Done (latest first, at most 8)
- **641c1cd DEPLOYED 2026-12-05:** card manipulation — drag ±48/32 px, tilt ±8°, gyro ±6°, total ±10°, double-tap reset; touch-action pan-y keeps page scroll; transform-only (CLS 0).
- **2cb2b46 DEPLOYED:** card under hero, compact 560 px + gold CTA → #calculator-section (existing smooth-scroll; ribbon 4-lang strings, zero new .po).
- **1abf4d1 DEPLOYED:** gyro tilt on touch (iOS tap-permission); logo re-keyed thresh=12 (white patch gone); header one-row nav (container 1400, compact links, gold drop-shadow).
- **5d30713 + 7508abc DEPLOYED:** globe scene = alt generation (114 KB webp); header logo = keyed transparent lynx lockup 573×320 (Santa hat removed), img attrs 573×320.
- **f0b0f1a + cb98868 DEPLOYED:** New Year 2027 refresh — 3-layer snow + gold flakes/sparkles (static/css/new-year-theme.css), 3D globe card (new-year-globe.css + index.html), flat card on touch, alt-string i18n pl/ru/uk; 114 tests.
- **Bot stack DEPLOYED 2026-12-05 (bbedd56..58be085):** funnel+navigation, FAQ+Gemini facts-only, dialog mirror, open-door leads, Anna account command, throttling 60/min with one warning; IG-email diagnosis: Meta form lost Email question 23.09.2026 — Anna fixes.
- **74c6c73 + audit step 2 (674325f..f77b76c) DEPLOYED:** admin path from env + login throttle; rate limits, SRI, JSON-LD, sitemap real domain, robots/llms fixes.
- **16ec955 + 9a2f789 + b9a916d/5ac6d37 + 99cb8b5/6088dfa DEPLOYED 2026-12-02:** a11y 84, fonts one link, page-scoped libs, WebP icons/uploads (media 3.4 MB → ~1 MB).

## Metrics
- PageSpeed mobile: Performance 72, LCP 7.9 s (element unidentified), CLS 0; desktop 80. Card now under hero → LCP candidate, ?v=9 owed.
- SSL Labs A+; SecurityHeaders B (until CSP_ENFORCE). Homepage media ~1 MB + card 114 KB lazy.

## Next
1. PSI mobile `https://goldclean2026.pl/pl/?v=9`: record Performance/LCP vs 72/7.9 s + LCP element; if regressed → `fetchpriority="low"` on .ny-globe-scene (templates/core/index.html) or smaller crop or position revert.
2. CSP: server `docker compose logs web 2>&1 | grep 'CSP violation'` → clean → `CSP_ENFORCE=True` in server .env + `docker compose restart web` → SecurityHeaders A.
3. Translation pass: fill msgstr in locale/{pl,ru,uk}/LC_MESSAGES/django.po (bot fields + new strings); `makemessages -a --ignore=./venv --ignore=./venv/*` then compilemessages.

## Open
- Untracked spares (intentional): static/images/new-year-logo-source.png, new-year-scene-2027-alt.png.
- Owner queue: og-image.jpg 1200×630; .env.bak* in .gitignore; hero button rename (ZŁÓŻ ZAMÓWIENIE → UMÓW SPRZĄTANIE); Anna fixes Meta Email question; CAA record; Mini App after 3–7 days of bot stats.
- 📌 Owner-planned cool animation on .ny-globe-card; mid-width 992–1399 px nav wrap pre-existing.
- Server incident 2026-12-04 (~1 h down, provider reboot) cause unknown — check RAM graph; code deploys use restart web.
- makemessages needs --ignore=./venv locally; LCP element unknown; CSP report-only; no CAA/DNSSEC/SPF/DMARC.

## Decisions (why, at most 8)
- Owner deploys: assistant commits only; push/pull/restart by owner; packages pull-safe.
- Theme = "elegant 2027 refresh", no zodiac main theme (Polish audience; lunar Goat starts 06.02.2027); lynx = Witcher 4 easter egg (School of the Lynx, Ciri, release 2028).
- Full-bleed 16:9 scene art lives in framed globe card; header = transparent keyed lockup (CSS max-height+width:auto keeps aspect).
- White-bg keying = corner floodfill thresh=12 (thresh=0 left off-white patch); assets verified by pixel metadata only, never opened.
- Card CTA reuses calculator anchor + ribbon 4-lang strings: no second order path, no new .po.
- Manipulation clamps ±48/32 px, ±8° drag / ±6° gyro / ±10° total; pan-y keeps scroll; double-tap resets.
- Bot opt-in deep-link; language = form language; texts editable in SiteConfiguration; one funnel notification per lead.
- Russian comments/commits, English chat; Python type annotations; WebP on create only; CSP report-only → enforce via env.