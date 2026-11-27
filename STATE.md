# STATE

Updated: 2026-11-28 (after audit step 1)

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); audit-driven hardening in progress on main.

## Done (latest first, at most 8)
- Audit step 1 committed: bd89544 (env-based Telegram creds, dev console email, Decimal price, llms.txt routes + robots dedup + dead sitemap removal, branded 404/500, admin exception logging). All verified: check ✓, makemigrations --check ✓, fresh-DB migrate ✓, full test suite OK.
- Migration history fixed: 84bdbbe removed duplicate whatsapp_link AddField (two 0006 branches both added it; fresh DBs crashed; production unaffected). Owner approved the surgical edit.
- AUDIT_PLAN.md committed (54c37b4): 31 findings security/SEO/performance with evidence + verification commands.
- Git hygiene: 122 "modified" files were CRLF phantoms — resolved via core.autocrlf=input (no destructive checkout; guard blocked it, config-only fix is equivalent); data_dump.json untracked + ignored (7a62734).
- ak setup: 4 role agents, 5 rule skills, settings.json, model-routing.json (architect rerouted gemini→deepseek: gateway 404s on gemini-4-argon).
- Server→local sync: cabbfd3 pulled; 23 conflicts resolved server-side; local pre-sync versions in stash@{0}.

## Next
1. OWNER: revoke leaked Telegram token in @BotFather, then add TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_IDS to the server's .env (commands prepared in chat, 2026-11-28) — do this BEFORE deploying bd89544 to production, or Telegram notifications on prod stop.
2. OWNER browser gate: local stack (commands prepared) → check /pl/, /robots.txt, /llms.txt, a bogus URL (404 page), /sitemap.xml.
3. Push 6 local commits to origin/main (owner's call), then server pull + restart.
4. Audit step 2 (see AUDIT_PLAN.md §4): S2 rate limiting, S3/S4 transport+cookie hardening, S7 pinned third-party scripts, P3 manifest storage, P1 image conversion, E2 JSON-LD, E9 consent banner.

## Open (blockers, questions, known bugs)
- Local dev DB volume (cleaning_service_pg_data) is from the diverged migration branch and must be dropped (owner-approved; guard blocks agent-run docker volume rm): `docker compose down -v` then start with the port-override compose (.qwen/tmp/compose.local-ports.yml; gym_app occupies 8000/5432).
- ak headless dispatches (route.py) run WITHOUT shell tools — architect had to classify statically; git/diff work must stay in the main session until fixed (retro candidate).
- `python manage.py test` without --noinput hangs on the leftover-test-DB prompt in non-TTY runs; always use --noinput in docker compose run.
- Repo has only ONE real test (orders integration flow); other apps' tests.py are stubs.
- stash@{0} "local changes before pull" still held; diff before dropping.
- No linter/formatter configured (TODO(owner) in QWEN.md); venv/ is a Windows leftover.

## Decisions (why, at most 8)
- Take server side for sync conflicts: production is the deployed truth; local versions were older copies.
- Surgical edit of applied migration 0006_promobanner (remove dup AddField): owner-approved exception to the never-edit-applied-migrations rule; prod never re-runs it, fresh DBs become linear.
- CRLF phantoms resolved by autocrlf=input config, not bulk checkout: non-destructive equivalent after the guard blocked `git checkout -- .`.
- data_dump.json (customer PII) untracked: PII must not live in git; history purge deferred pending GitHub repo visibility check.
- GitHub pushes from the server use a PAT (classic, repo scope) + credential.helper store; repo URL renamed to GoldClean.git.
- Commit directly to main, never auto-push; deploys are owner-run prepared commands.
- Never automate: live Stripe calls, real Gmail/SMTP sends, anything on the production server/DB.
