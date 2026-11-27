# STATE

Updated: 2026-11-27 16:15

## Goal
Live multilingual Django site for Gold Clean (Warsaw cleaning service); feature work continues on main.

## Done (latest first, at most 8)
- ak setup committed: c9a4ad5 (QWEN.md, STATE.md, .qwen/ agents+skills+settings+routing) — local only, not pushed.
- Synced server work: /root/goldclean commit cabbfd3 pushed to origin/main (PAT auth), pulled locally; 23 conflicted files resolved server-side (local versions kept in stash@{0}); accounts/signals.py deletion accepted; .gitignore merged (server secrets block + ak block).
- ak setup: 4 role agents (backend-dev, frontend-ui, devops, content-i18n), 5 rule skills, settings.json, model-routing.json (all phases verified).

## Next
1. SECURITY: Telegram bot token is hardcoded in config/settings.py and now in GitHub history — revoke via @BotFather, move to .env (owner deferred to right after the sync).
2. Review the ~122 still-uncommitted local modified files: decide per unit whether they are real local work or stale copies of server state; commit or discard coherently.
3. Push c9a4ad5 to origin/main (owner's call); run server cleanup: `git remote set-url origin https://github.com/Andrey99-art/GoldClean.git` + `git config credential.helper store` in /root/goldclean.

## Open (blockers, questions, known bugs)
- 122 uncommitted local modified files remain in the working tree (includes edits to applied migrations — suspicious, possibly stale copies).
- Restart Qwen once to load the new .qwen/agents + settings.json; accept the workspace-trust prompt.
- stash@{0} "local changes before pull" holds the pre-sync local versions of the 23 conflicted files — diff before dropping.
- No linter/formatter configured (TODO(owner) in QWEN.md).
- `venv/` in repo is a Windows leftover, unusable on this Linux machine.

## Decisions (why, at most 8)
- 4 agents (backend-dev, frontend-ui, devops, content-i18n): owner selected all four proposed roles.
- Commit directly to main, never auto-push: matches existing history and solo workflow.
- pip + requirements.txt, not uv: Docker build depends on requirements.txt.
- Never automate: live Stripe calls, real Gmail/SMTP sends, anything on the production server/DB.
- Take server side for the 23 sync conflicts: production is the deployed truth; local versions were older copies (missing webhook/Telegram features).
- GitHub pushes from the server use a PAT (classic, repo scope) + credential.helper store; repo URL renamed to GoldClean.git.
