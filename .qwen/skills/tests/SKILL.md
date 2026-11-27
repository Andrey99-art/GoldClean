---
name: tests
description: Conventions for Django tests in this repo. Applies when editing tests.py or tests/ directories.
paths:
  - "**/tests.py"
  - "**/tests/**"
  - "**/test_*.py"
---

# Tests — repo conventions

- Plain Django `TestCase` + `django.test.Client` in each app's `tests.py` (no pytest in this repo).
- Build data in `setUp()` with real models (`Service`, `City`, `AdditionalService`, ...); resolve URLs with `reverse()`.
- Prices are `Decimal` — compare with `Decimal("...")`, never floats.
- The flow that must keep working: calculator API (core) → session → order creation (orders). `orders/tests.py` holds the integration test for it; extend it rather than starting parallel structures.
- No live external calls in tests: no Stripe, no Gmail/SMTP, no network. Mock or use test keys.
- Header comment style: `# ПУТЬ: ...` / `# КОНТЕКСТ: ...` at the top of test files.

## Running
- `docker compose exec web python manage.py test` (all) or `... test orders` (one app)
- Tests need the Docker stack up (`docker compose up -d`); they run against a throwaway test DB.
