# Release report

The [LinkedIn workspace release](NETWORK_REPORT.md) adds company analytics, ranking and invitation workflows. See that report for the latest test results.

**Assessment — ready for a private staging trial. Public release remains blocked.** The application and its local workflows run. Production credentials, live OAuth consent, storage permissions, monitoring, a dependency review and a staged deployment remain outstanding.

## Architecture and repository

```text
Browser ──HTTPS── Caddy ── FastAPI ── React static files
                            ├── account service ── control tables
ChatGPT ──OAuth── /mcp ─────┤
                            ├── tenant router ── SQLAlchemy pool ── user schemas
                            ├── job, profile, referral and tracker services
                            └── task journal ── Redis ── Celery workers
                                           ↑             ├── ATS / Google / SMTP
                                      Celery beat        └── Drive or S3
Recipient ── /r/{key} ── owner lookup + link check ── verified file stream
Backup job ── pg_dump ── encrypted volume ── operator-managed offsite copy
```

| Location | Responsibilities |
|---|---|
| frontend/src/main.tsx, linkedin.tsx, accounts.tsx, visuals.tsx, lib.ts, style.css | Dashboard, registration, job and referral workflows, account controls, HTTP client, components and responsive styling |
| backend/app/main.py, auth.py, config.py, tenancy.py, db.py | REST, sessions and roles, managed settings, tenant selection, transactions and schema |
| backend/app/services | Job normalization, matching, parsing, resume versions, sharing, contacts, invitations, analytics |
| backend/app/integrations | Public job_sources and boards, restricted model ranking, Drive, Gmail and conditional partner boundary |
| backend/app/worker.py, scanning.py, demo.py | Celery and schedules, ClamAV, isolated temporary sample data |
| backend/migrations/versions | Alembic upgrade history |
| mcp_server/server.py | Official SDK, tool permissions, Streamable HTTP and OAuth verification |
| backend/tests, scripts, .github/workflows/ci.yml | Regression tests, browser, live board, isolation and recovery checks, operator CLI and CI |
| Dockerfile, docker-compose.yml, compose.workers.yml, compose.production.yml, deploy | Local and staging deployments, Caddy, backup job and example configuration |

### Data isolation and migrations

The public schema contains accounts (random 128-bit ID, unique email, Argon2id verifier, one-use challenges, role, MFA, API/MCP digests, issuer subject), sessions (digest, user, expiry and client), throttle windows and audit events. It also retains the original owner tables. A registered user never supplies the database name or schema. A verified identity selects a validated `cc_<account_id>` schema or a private SQLite file. Each request or tool call receives a transaction. PostgreSQL uses a shared SQLAlchemy pool with explicit schema translation. Local development uses separate files next to the control database.

| Per-workspace table | Purpose and important relations |
|---|---|
| candidate | One master file, extracted profile, preferences |
| jobs | Unique listing fingerprint, normalized fields, match, saved flag |
| resumes | Job foreign key and unique job/version, sections, ATS snapshot, PDF/DOCX and provider references |
| contacts | Unique validated profile URL, indexed normalized company, user-provided details |
| history | Job and optional resume foreign keys, status, notes, dates, contact and outcome |
| vault | Encrypted OAuth grants and short-lived state, keyed by integration |
| shares | Capability, resume ID, provider, format, indexed expiry, revocation and access count |
| records | Indexed activity type/time, tasks, queue, mail summaries, sharing events, schedules and notifications |

Run `alembic upgrade head`, `alembic current` and `alembic check`. Revision 27d4d43f69eb creates the original tables. 6311a0b0fbd1 adds identity, activities, links, tracker fields and indexes. c36158e12168 adds a unique indexed personal API key digest. Revision 3ac29961ae7f adds linkedin_identities and linkedin_flows to the control schema. Verified accounts receive current tenant tables during provisioning. See [the runbook](PRODUCTION.md) before evolving populated schemas.

Dedicated databases and processes provide separate secrets, backup boundaries and a smaller failure scope with higher operational cost. Shared tables with PostgreSQL row-level security would require tenant keys, tenant-aware constraints and policies across every legacy query. This version uses separate namespaces to preserve the existing single-candidate model. **The database service role can reach multiple schemas.** Application routing is the isolation boundary. This release does not implement RLS or independent database principals for each registered user. Use dedicated instances for independent trust domains. The default workspace response still loads the user's entire job, history, resume metadata and contact collections. Search, activity and contact APIs have pagination. Load-test and paginate the dashboard before large-scale rollout.

## Functional and security review

- Passwords use Argon2id. Verification and reset proofs expire after 20 minutes. Session secrets are random, stored as digests and issued as HttpOnly SameSite=Lax cookies with Secure on HTTPS. Registered sessions expire in 12 hours and can be revoked. The legacy owner uses an encrypted cookie and separate host secret. Changing its APP_TOKEN invalidates its cookies.
- TOTP enrollment requires the password, a time-limited setup and a valid code. Recovery codes are single-use digests. Login checks the last accepted TOTP step. Reset or enabling MFA invalidates personal API/MCP tokens. Registered APP_TOKENs are full workspace REST credentials. They do not grant account-management or MCP access. Session management requires browser authentication. Only admins may read the limited central security audit. Roles never select another user's workspace.
- Assign or remove the audit role with `python -m scripts.manage_account member@example.org --role admin` or `--role member`. Use a trusted operator environment. API mutations require X-CareerConnect set to 1. Production rejects mismatched browser origins. Cross-origin API access is disabled. Database counters limit authentication attempts by source and address. Apply additional edge quotas on public links, MCP, uploads and expensive API calls.
- The application uses parameterized ORM queries, validated schema names, bounded uploads, PDF/DOCX signature and archive checks, CSV validation and formula-safe CSV export. Optional ClamAV fails closed when configured. Automated job retrieval builds requests only to known service endpoints. User-entered URLs remain references. Review destination links before opening them. Imported text cannot supply model-generated resume claims. Optional models return indices into supplied facts. Users must verify the underlying profile and final PDF.
- Matching weights are skills 45, role 15, projects 10, location 10, education 10 and experience 10. Unknown education and experience requirements receive partial credit. The learning plan uses recognized gaps and job titles. This is a heuristic, as are ATS coverage, duration extraction and contact ranking. No prediction of recruiter decisions is implied.
- Per-tenant Google vault encryption keys derive from a protected root and the verified tenant ID. The legacy owner retains its existing key. Resume contents, contacts, activity and capability URLs in the database still need encrypted disks, restricted database access and backup controls. Short links contain a routing prefix plus 128 random bits. Possession authorizes a download until expiry or revocation. The app checks the current cloud bytes against the stored version and serves them without redirects. It records creation, renewal, revocation and downloads. The separate direct Google public permission must be revoked separately. Previously downloaded copies cannot be recalled.
- Account deletion removes the active tenant schema or file, account and sessions. It does not erase existing external Drive/S3 copies, direct permissions, Gmail drafts, audit records or historical backups. Before public rollout define deletion and retention procedures with the providers, including handling data restored from backups.
- With Redis configured, resume processing, discovery, uploads, sharing verification, Gmail operations and account mail run in workers. Beat checks every 15 minutes for the selected UTC hour. Recommendations and reminders appear inside the app. A task key and transaction prevent replay after successful completion. Search, daily discovery and mail reads retry twice. Account delivery retries three times. External writes are not blindly retried. Inspect provider receipts on uncertain failures. Broker delivery after commit is not atomic. A broker outage or abrupt worker loss can leave queued rows requiring reconciliation. OAuth exchanges, recipient downloads and MCP tools still perform request-time provider calls.

## Verification evidence

| Check | Observed result |
|---|---|
| Baseline before edits | 19 pytest tests passed and the two-instance check passed |
| Initial LinkedIn suite | 49 tests passed, covering LinkedIn identity and manual outreach, accounts and roles, MFA, keys, tenant boundaries, jobs, matching, parsing, referrals, tracking, sharing, mocked providers, MCP, scheduling and configuration |
| Browser with compiled React and temporary SQLite | Passed signup, local email verification, sign-in and global sign-out. Then passed the legacy owner journey through DOCX upload, manual job, PDF download, contacts, referral regeneration, queue, manual status and tracker. Checked widths of 390 and 1100 pixels, including all six LinkedIn views, job save, skill matching and a manual request handoff. |
| Two separate loopback backends | Cross-user REST, owner cookies and MCP checks passed |
| PostgreSQL 16 | Before the LinkedIn update, migrations and model comparison passed. Two tenant schemas passed 40 concurrent database reads and 20 authenticated API reads. Restored a pg_dump into a different database and verified both vault markers. |
| Redis and Celery | A real broker and worker completed a local search task. Additional tests cover duplicate execution, account-mail handoff, resume processing and reminders with Gmail unavailable. |
| Static checks | TypeScript/Vite build, Ruff, Alembic check, shell syntax and Compose configuration for local, worker and production files passed. No full deployment of the updated production image was run. |
| Dependency review | npm audit reported zero findings. pip-audit identified Pillow 13.0.0, CVE-2026-137940, with no fix version listed. The configured index offered no newer version. Recheck and resolve before public launch. CI includes a dependency gate and may fail until resolved. |

These are functional and configuration checks. A third-party security assessment, production load test, live malware scan, full disaster recovery exercise and live OAuth/ChatGPT acceptance are outstanding.

## Integration status and external checklist

| Integration | Evidence and remaining action |
|---|---|
| Stripe and Meesho | Public Greenhouse and Lever responses validated at check time. Stripe returned 719 records, 42 India location matches and 8 early-career keyword matches among those. Meesho returned 62, 57 and 14 respectively. Counts vary. This verifies feed retrieval, not individual eligibility. |
| Ashby, additional ATS boards and Adzuna | Generic public ATS support. Supply the employer board slug. Adzuna India uses an authorized key and the first results page. Its response handling was tested with a mock. Check license and quotas. |
| LinkedIn, Naukri, Indeed, Foundit, Internshala, Google Careers, Microsoft Careers and Amazon Careers | User-entered listings or supported Gmail alert links. LinkedIn also provides a filtered search handoff in the dashboard. No direct site search, private scraping or browser automation. The Gmail parser checks up to 40 matching messages from 30 days. It imports complete labeled HTML links and leaves ambiguous links for review. Broad host labels are hints. Alerts and manual records are unverified. |
| Availability | Nonempty complete public ATS feeds update last verification and flag missing records. Failed or partial searches do not prove expiry. Adzuna, email and manual listings need individual review. Salary, requirements and dates can be missing. |
| Google, SMTP, Drive, Gmail and S3/R2 | Provider clients implemented. Local email files and mocked integrations tested. Configure real sender and domain, Google scopes, test users, private bucket or Drive, and HTTPS. Verify uploads, refresh, access, revocation and draft creation in staging. No live provider write was performed. |
| LinkedIn identity | [OpenID Connect setup](LINKEDIN.md). Official discovery metadata checked. Mocked signed token, UserInfo, account binding, MFA, disconnect and expiry tests passed. A live developer app and account consent are still required. |
| LinkedIn invitations | Manual queue and status tracking work. Conditional adapter requires an approved client, agreement, grant, valid OAuth, authorized member ID, consent and confirmation. No client or live endpoint is enabled. Obtain formal approval and implement the contracted SDK binding before using this path. |
| ChatGPT and AI | 17 MCP tools registered. Tested local HTTP, account keys and simulated signed OAuth claims. Configure an external issuer and actual ChatGPT connector, then verify two accounts. AI ranking defaults to local. No paid model or live ChatGPT connection was used. |

For launch, complete the [deployment and provider checklist](PRODUCTION.md), configure [MCP authorization](mcp_server/README.md), rehearse rollback, verify monitoring and reconcile the open security and scaling work above.
