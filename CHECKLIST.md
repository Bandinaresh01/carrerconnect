# Repository audit and delivery checklist

Baseline 5109538. The initial 19 pytest cases passed before any source change. Source review covered the existing React views, FastAPI routes, SQLAlchemy models and Alembic, shared service functions, Google OAuth, CSV validation, MCP tools and Compose launcher. Existing owner authentication uses a single owner secret, not registration. Candidate ID 1, the vault keys and global selects require isolated database routing before allowing multiple accounts.

| Milestone | Starting point | Work and verification |
|---|---|---|
| 1 Audit | Existing history and tests | python -m pytest -q and python -m scripts.check_isolation |
| 2 Authentication | Owner token only | Registration, password and Google login, recovery, TOTP, sessions and roles |
| 3 Tenancy | Manual deployments | Automatic account routing, pooled schemas, SQLite files, concurrent isolation and migrations |
| 4 Sources | Greenhouse, Lever, Ashby and limited IMAP | Authorized feeds, alert imports, verification and expiry |
| 5 Matching | Four factors | Education and project evidence, learning plan |
| 6 Resume | PDF and DOCX, profile review, immutable versions | ATS coverage, comparison and evidence checks |
| 7 Sharing | Private DB copies and Drive | Object storage, revocable expiring capabilities and access statistics |
| 8 Google | Drive upload, no Gmail | Revocation, Gmail sync and drafts |
| 9 Connections | CSV normalization | Relevance ranking and search |
| 10 Invitations | Manual drafts | Queue, replay, history and length including link |
| 11 Partner | No approval | Fail closed with conditional adapter |
| 12 Tracking | Five states | Extended events, reminders, analytics, export |
| 13 Workers | No scheduler | Redis, scheduled work, retries, status and notifications |
| 14 MCP | 12 tools for owner | Per-account access, scopes and additional tools |
| 15 Frontend | Nine existing pages | Extend existing purple dashboard and authentication UI |
| 16 Security | Upload validation, cookies, encrypted OAuth | Secret delivery, boundaries, throttling, scanning and monitoring |
| 17 Deployment | Local Compose | HTTPS, backup, recovery and production settings |
| 18 Acceptance | Existing browser journey | Repeat regression tests and document external boundaries |

## Delivery and verification

Run commands from the repository root after the [installation steps](README.md). The [report](REPORT.md) distinguishes simulated tests, live reads and unavailable services. Commands below select checks for each milestone. The combined suite is the regression gate.

| Milestone | Delivered and remaining dependency | Reproduce |
|---|---|---|
| 1 | Baseline recorded before implementation | `python -m pytest -q` at revision 5109538 |
| 2 | Accounts, MFA, role and session checks passed. Google and SMTP need live configuration | `python -m pytest -q backend/tests/test_accounts.py` |
| 3 | PostgreSQL concurrency, migration, restore and dedicated instances passed | `python -m scripts.check_postgres` and `python -m scripts.check_isolation` |
| 4 | Public board reads passed. Additional sites use permitted fallbacks | `python -m scripts.check_sources` and `python -m pytest -q backend/tests/test_jobs.py` |
| 5 | Six-part scoring, gap recommendations and offline ranking implemented | `python -m pytest -q backend/tests/test_jobs.py backend/tests/test_ranking.py` |
| 6 | Parsing, immutable generated files, coverage and comparison passed | `python -m pytest -q backend/tests/test_parsing.py backend/tests/test_resumes.py` |
| 7 | Private storage, verified downloads, expiry and revocation tested with mocks. Requires a real provider and HTTPS | `python -m pytest -q backend/tests/test_sharing.py` |
| 8 | Google state, Drive publication and Gmail import/drafts tested locally. Requires OAuth consent | `python -m pytest -q backend/tests/test_drive.py backend/tests/test_mail.py` |
| 9 | CSV import, validation and contact selection | `python -m pytest -q backend/tests/test_contacts.py` |
| 10 | Python character bound, selected link, drafts, queue and status | `python -m pytest -q backend/tests/test_referrals.py backend/tests/test_sharing.py` |
| 11 | Disabled by default. Requires contracted SDK, approval, authorization and member IDs | `python -m pytest -q backend/tests/test_referrals.py -k partner` |
| 12 | Application timeline, stats and safe export | `python -m pytest -q backend/tests/test_referrals.py -k stats` |
| 13 | Live broker check and scheduled task tests. Enable workers in deployment | `python -m scripts.check_redis` and `python -m pytest -q backend/tests/test_worker.py` |
| 14 | MCP server, tool permissions and HTTP checks passed. Live issuer and connector pending | `python -m pytest -q backend/tests/test_mcp.py backend/tests/test_oauth.py` |
| 15 | Compiled dashboard and browser flows passed | `npm --prefix frontend run build` then `python scripts/browser_check.py` |
| 16 | Security review and isolation checks completed. Open dependency advisory and live scanner validation | `python -m pytest -q backend/tests/test_api.py backend/tests/test_accounts.py`, `pip-audit`, `npm --prefix frontend audit` |
| 17 | Local, worker and production Compose definitions validated. Live staging deployment pending | `docker compose config --quiet`, `docker compose -f docker-compose.yml -f compose.workers.yml config --quiet`, `docker compose --env-file deploy/.env.example -f compose.production.yml config --quiet` |
| 18 | Regression suite, compiled browser checks, docs and delivery archive. External acceptance remains open | `python -m pytest -q`, `alembic check`, `python scripts/browser_check.py` |
