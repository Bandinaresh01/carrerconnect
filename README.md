# CareerConnect AI

A private job-search workspace for one candidate. The dashboard and 12 MCP tools share one FastAPI process, one database and the same Python services. The default matcher and resume builder run locally without API credits.

## Quick start with PostgreSQL

From a fresh checkout, install Docker Compose v2 and Python 3.12. The setup script generates four independent secrets and refuses to overwrite an existing .env. Skip it when using the already configured Cloud checkout.

```sh
cd careerconnect-ai
python3 setup_local.py
docker compose up --build -d
docker compose ps
curl http://localhost:3000/health
```

Open [localhost:3000](http://localhost:3000) and sign in with APP_TOKEN from the local .env. Keep that file private. The dashboard, API and MCP endpoint share port 3000. To stop the app and keep PostgreSQL data, run `docker compose down`. Compose overrides DATABASE_URL with the private db service and binds the HTTP port to loopback. Back up the pgdata volume and TOKEN_KEY securely. Never reuse demo data for a real application.

## Local start with SQLite

Use Python 3.12 and Node 22.12+ with npm. Run these commands in a fresh checkout from the project root on Linux or macOS. Skip setup_local.py if .env already exists.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt pytest
python setup_local.py
(cd frontend && npm ci && npm run build)
python -m alembic upgrade head
python -m uvicorn backend.app.main:app --port 3000 --no-access-log
```

The owner database defaults to storage/career.db. For an existing PostgreSQL server set DATABASE_URL to a SQLAlchemy postgresql+psycopg URL before running migrations. The local and Compose databases are separate. For hot reload, leave the API running and run `cd frontend && npm run dev` in a second terminal. Use the built UI for OAuth callbacks.

### This Cloud checkout

The development environment already has dependencies, a frontend build, a generated .env and a migrated, empty owner database. A temporary sample preview uses port 3000. To start a separate private instance on the same computer, run the following and use a private port forward to 3001. Set the corresponding BASE_URL in .env when configuring integrations.

```sh
cd /workspace/careerconnect-ai
BASE_URL=http://localhost:3001 .venv/bin/python -m uvicorn backend.app.main:app --port 3001 --no-access-log
```

To launch the example separately on a local machine without integration credentials, use `DEMO=true python -m uvicorn backend.app.main:app --port 3000 --no-access-log`. This mode skips owner login, disables MCP and account integrations, and stores sample sessions in memory. It is intended only for private testing with synthetic files. Closing a session, eviction or restart can discard changes.

## Walkthrough

1. In **My Profile**, upload a text PDF or DOCX. Check the first line, contacts and section boundaries, then save corrections. Separate project blocks with a blank line. Set preferred roles and locations using commas.
2. In **Job Discovery**, enter keywords and a city. Typing filters stored jobs. **Search boards** fetches configured public feeds. **Add job** imports a supported board URL or saves pasted title, company, location, description and optional URL. Stored jobs persist after postings close. Recheck availability and eligibility on the employer site.
3. Open a job for matching evidence. Strong matches score at least 75. Save a role to the tracker or open **Resume Builder**. Generate, review and download each version. Each job keeps immutable snapshots separate from the master file.
4. To use Drive, connect the account under **Integrations**. Upload a specific PDF or DOCX and approve a separate sharing prompt only if anyone with the link should have read access.
5. Under **My Connections**, import Connections.csv from your official LinkedIn export. Select a company match, role and optional resume. Review the Python-validated message and click **Copy message** and **Open LinkedIn profile**. You send the request manually. No LinkedIn credentials are used.
6. In **Application Tracker**, select the job, status and resume version. The timeline keeps earlier states. Removing a bookmark leaves an existing application history intact.

## Operation and privacy

- Use one deployment per candidate. Serve behind HTTPS with trusted host restrictions, rate limits and request size limits before remote use. Do not log headers, bodies, OAuth callback query strings or credentials. The owner and MCP tokens are different. Browser sessions use an encrypted HttpOnly SameSite cookie with a 12-hour lifetime. Rotate APP_TOKEN or MCP_TOKEN by replacing the value and restarting. Changing TOKEN_KEY also invalidates stored OAuth data.
- Profile data, uploaded originals, connection records, generated documents, job listings and status history live in the database. Only OAuth data has field-level encryption. Use encrypted disks and backups. Replacing the master updates profile data and scores. Existing versions remain unchanged. The MVP has no automatic retention policy. Deleting local data does not revoke Google permissions or remove Drive copies.
- Default feeds are public Stripe (Greenhouse) and Meesho (Lever) listings. Customize JOB_BOARDS in .env. The app reads up to 12 boards per refresh, prioritizes roles and junior titles for freshers, and returns a bounded list. Configure IMAP_HOST, IMAP_USER, IMAP_PASSWORD and IMAP_FOLDER only for a mailbox you control that permits TLS IMAP with an app password. **Read alerts** processes direct board links in the newest 20 messages without following tracking redirects. Unsupported sites require pasted descriptions.
- No model is required. To use Ollama locally, run `ollama pull qwen2.5:7b`, start the Ollama service and set AI_PROVIDER=ollama. With Compose, set OLLAMA_URL to an address reachable from the app container, such as http://host.docker.internal:11434 if your host firewall and binding permit it. Do not expose Ollama publicly. For OpenAI, set AI_PROVIDER=openai, OPENAI_API_KEY and OPENAI_MODEL. Enabling either model sends the job text, skills and project blocks to the configured provider when tailoring. Keep personal details out of these fields. OpenAI API usage is billed separately from ChatGPT subscriptions.
- For Google, create a Web application OAuth client with the Drive API enabled. For the default local URL register http://localhost:3000/api/google/callback. Use the corresponding HTTPS callback for remote deployment. Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, restart, then connect the account in the UI. The app requests drive.file access and organizes private uploads as CareerConnect AI → company → job title. Managed Google accounts may block sharing.
- Read [the ChatGPT connector instructions](mcp_server/README.md) for OAuth provider settings, scopes and developer mode. The application provides the MCP resource server. Registration and sign-in are separate steps. Restart after configuration changes. Never place tokens in a ChatGPT prompt.

## Verification

```sh
source .venv/bin/activate
python -m pip install pytest ruff playwright
python -m pytest -q
ruff check backend mcp_server scripts setup_local.py
python -m alembic check
(cd frontend && npm run build)
python -m playwright install chromium  # skip if chromium is installed
python scripts/browser_check.py
docker compose config -q
```

Pytest uses a fresh in-memory database for every test. The browser script uses a temporary SQLite database, random credentials and an ephemeral loopback port. It checks login, DOCX upload, job entry, PDF download, CSV import, clipboard copy, profile URL, tracking and page widths. It never submits an application, opens LinkedIn or sends a message. External Drive and model tests are mocked.

## Implementation log

The local start and pytest commands above apply throughout. The UI build is needed from phase 9 onward.

1. FastAPI, owner authentication, transactional SQLAlchemy storage and Alembic migrations. Checked preference edits, invalid input and unauthorized access.
2. Validated 5 MiB PDF and DOCX uploads, stored original and editable text sections. Assumes a name on line one, English section labels and selectable text. Review multi-column layouts, headers and unlabeled content before generating.
3. Search stored jobs or refresh configured Greenhouse, Lever and Ashby public boards. Set JOB_BOARDS to comma-separated provider:slug entries. Pasted HTTPS URLs are stored without arbitrary fetching. Optional IMAP settings read only the last 20 messages in a dedicated folder for direct supported board links. No LinkedIn requests. Scoring uses skills 65, role 15, location 10, experience 10. A fixed vocabulary and duration heuristics may miss synonyms or misread requirements. Review the gaps.
4. Immutable PDF and DOCX snapshots use one-column text and reorder skills and blank-line separated project blocks. Local ranking works offline. Set AI_PROVIDER=ollama with a running OLLAMA_URL and installed OLLAMA_MODEL or explicitly opt into openai with a separately billed API key. These providers receive project and skill text and the listing. They return validated indices only. Failure uses local ranking. Install DejaVu Sans for Unicode PDFs.
5. Google Drive OAuth with PKCE, encrypted refresh credentials, private folders and explicit public permission. Tested using mocked Drive calls. Enable Drive API, create a Web OAuth client, configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and register BASE_URL/api/google/callback exactly. Add yourself as a test user if needed. Connect from Integrations. Revoke links or account access in Google. Drive permission changes outside this app are not synchronized.
6. Import an official UTF-8 Connections.csv. Update by canonical profile URL. Company matching normalizes selected legal suffixes and India. Verify current employment manually. Invalid rows are skipped.
7. Referral drafts use only company matches, a first name and optional public Drive links. Python checks the 200-character limit and retries shorter wording. No sending. Application status events reference an optional version and retain history.
8. All 12 tools passed Streamable HTTP tests with the official MCP Python SDK v2, including bearer rejection and Drive consent. See [connector setup](mcp_server/README.md) for remote OAuth, private downloads and client limitations.
9. The React, TypeScript and Tailwind UI covers all nine views. Build with npm ci and npm run build inside frontend. Verified the private workflow and responsive widths using Chromium. Photos in the optional sample mode are from Unsplash, with photo IDs in frontend/public/photos. Names and example listings are illustrative.
10. Multi-stage Docker build, Compose with PostgreSQL health checks, isolated tests, Chromium regression script and setup documentation. Tested both SQLite and a fresh PostgreSQL 16 instance with Alembic and a version-linked application.

## Code map

| Area | Main files |
| --- | --- |
| Authentication and REST | backend/app/main.py, config.py |
| Persistence | backend/app/db.py, backend/migrations |
| Profile and document generation | backend/app/services/parsing.py, resumes.py |
| Search and scoring | backend/app/services/jobs.py, matching.py |
| Network and tracking | backend/app/services/contacts.py, referrals.py |
| Service adapters | backend/app/integrations/boards.py, drive.py, ranking.py |
| ChatGPT tools | mcp_server/server.py |
| React dashboard | frontend/src/main.tsx, visuals.tsx, lib.ts, style.css |

## MVP limits

- This is a personal single-user app. It loads the current workspace into the browser in one request. Large datasets may require pagination and background workers.
- Matching uses text evidence and transparent rules. It cannot establish qualification or infer accurate experience duration from arbitrary dates. Review results, uploaded sections and final documents. The resume builder prioritizes relevant existing text, limiting long lists to 18 skill entries and four project blocks. It does not rewrite achievements.
- Company matching uses the uploaded company field. Employment may have changed. Legal name differences may require manual review. LinkedIn messaging, application submission and opening external sites remain manual.
- Google side effects cannot be rolled back with the SQL transaction. Check Drive before retrying an ambiguous upload failure. The app remembers permissions granted through its own interface only.
- HTTP retries are bounded for transient reads. The app avoids replaying ambiguous Drive creation requests. Query strings can contain OAuth codes, so keep access logging disabled as shown.

## Separate accounts for a small group

The default deployment still serves one owner. The admin launcher gives each person a separate FastAPI process, database, login token, encryption key, MCP credentials and browser hostname. The same code serves every instance. This is an instance-per-user design with manual provisioning. Only a trusted administrator should have shell, Docker or filesystem access. Anyone with access to the server account can read all instance secrets.

From the repository root, activate the Python environment and install backend requirements as in the SQLite instructions. For two example users, run the following once.

```sh
source .venv/bin/activate
python instances.py create alice --port 3101
python instances.py create bob --port 3102
python instances.py check alice
python instances.py check bob
python instances.py up alice
python instances.py up bob
```

The check and up commands use Docker Compose v2. Each account has a separate Compose project, private network, database password and PostgreSQL volume. Open http://alice.localhost:3101 and http://bob.localhost:3102 on the server computer. Use distinct hostnames because browsers share cookies across ports on the same host. For SQLite instead, build the UI once, then use `python instances.py local alice` and `python instances.py local bob` in separate terminals. SQLite and Compose data are independent.

- Private files are under storage/instances/ACCOUNT/.env with mode 600. The directory has mode 700. Share only that person's APP_TOKEN over a private channel. Keep the file, database credentials and encryption key on the server. Keep the separate MCP_TOKEN in a secure client credential store for local use.
- Each instance requires its own integration configuration. For remote access, use a distinct HTTPS hostname per instance and route it to that instance's loopback port only. Set BASE_URL to the public origin. Pin the correct MCP_SUBJECT for each account, set the correct OAuth audience and register each Google callback. Each owner connects their own Google account. Configure rate limits and TLS before exposing the service.
- Rotate APP_TOKEN or MCP_TOKEN by replacing only that value with a fresh random secret and restarting the instance. Keep TOKEN_KEY stable for existing encrypted credentials. Run `python instances.py down alice` to stop Alice's containers and retain her volume. Never reassign a previous account ID to another person.
- Run `python -m scripts.check_isolation` to validate two temporary Compose configurations and test two live SQLite backends. It uses synthetic credentials and profiles and checks cross-account token and cookie rejection.
- Self-service signup, password recovery, MFA, automatic user provisioning and a shared database with row-level authorization remain future work. Do not reuse one database across these instances.
