# CareerConnect AI

A React and FastAPI application for managing a job search, tailoring a resume from reviewed facts and preparing referrals. This release extends the original owner workspace. New accounts provision automatically. [Delivery checklist](CHECKLIST.md) · [Architecture, security, testing and integration report](REPORT.md) · [Production runbook](PRODUCTION.md) · [MCP setup](mcp_server/README.md) · [Vercel + Render deployment](deploy/VERCEL_RENDER.md)

## LinkedIn

See the [Company Intelligence and invitation guide](NETWORK_REPORT.md) for discovery filters, ranking rules, analytics and verification results.

Open **LinkedIn** to search jobs and recruiters, save listings, compare resume skills and prepare manual invitations. See [LinkedIn setup and permissions](LINKEDIN.md) to activate profile linking and sign-in for existing members.

## Start locally

Use Linux, Python 3.12, Node 22, npm and DejaVu fonts. On Debian or Ubuntu install `fonts-dejavu-core` for Unicode PDF rendering. Run commands from the project root. For an upgrade, back up the database and keep the old key material. Skip the setup script if .env already exists.

```bash
umask 077
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python setup_local.py
npm --prefix frontend ci
npm --prefix frontend run build
alembic upgrade head
alembic check
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 3000 --no-access-log
```

Open http://localhost:3000. Choose **Create account** and a password of 12 or more characters. Without an SMTP relay, open the newest private message under `storage/outbox` with a mail reader. Open its link and select **Verify email** within 20 minutes. Then sign in. The local outbox contains sensitive, one-use links. Keep it private. Never run development mode on a public server. Run `npm --prefix frontend run dev` in a second terminal for frontend work with the local API proxy.

Existing owners can still use **Owner token** with their generated APP_TOKEN. Keep that secret with the operator. Each registered user can instead issue their own API and local MCP credentials in **Security Settings**. Personal API keys are for API requests. The browser uses the user's session. Google-only users should use **Email password reset link** to set a password before managing MFA or API credentials.

## Try the workflow

1. In **My Profile** upload a text PDF or DOCX up to 5 MiB. Review the name, contact, projects, education and experience fields. Correct any parsing errors and set your preferred locations and roles.
2. In **Job Discovery** choose **Search boards**. Start with a broad keyword such as Python, then narrow by location and seniority. Full-board imports default to preferred locations. URL import supports public Greenhouse, Lever and Ashby listings. For other sources supply the job details and HTTPS URL. Check the original posting before applying.
3. Review the six score components and missing skills. Generate a resume for the job, compare changed sections and download PDF or DOCX. The master remains separate. Scores and ATS keyword coverage are estimates.
4. To share, configure a provider and HTTPS first. Select the job, version and format in **Resume Short Links**. Approve private upload, then separately approve the expiring link. Revoke it there. Direct Drive public permissions have their own revocation button.
5. Import your own LinkedIn Connections.csv with First Name, Last Name, URL, Company and Position. Review a matching contact, select an active resume link if wanted, generate and queue a message. Copy it, open the profile and send manually. Mark it sent only after sending.
6. Save statuses, interview notes, results and follow-up dates in **Application Tracker**. Export CSV. With workers running, enable daily discovery, optional Gmail alerts and in-app reminders under **Account Settings**.

## Docker development

Install Docker Engine and Compose v2. Run `python3 setup_local.py` once on a fresh checkout. Use one of these configurations at a time. Each stack binds the web app only on loopback. PostgreSQL data lives in a named volume.

```bash
docker compose up --build -d
docker compose ps
docker compose cp app:/app/storage/outbox ./storage/
docker compose down
```

Run the copy command after registering locally without SMTP. Use a private destination and remove expired verification mail. The following variant includes Redis, a worker, one scheduler and a shared development outbox.

```bash
docker compose -f docker-compose.yml -f compose.workers.yml up --build -d
docker compose -f docker-compose.yml -f compose.workers.yml ps
docker compose -f docker-compose.yml -f compose.workers.yml cp worker:/app/storage/outbox ./storage/
docker compose -f docker-compose.yml -f compose.workers.yml down
```

To run worker processes directly, set REDIS_URL to your private broker, configure PostgreSQL, migrate, restart the app and run each command in a separate terminal with the same settings.

```bash
celery -A backend.app.worker:celery worker --concurrency=2 -l WARNING
celery -A backend.app.worker:celery beat -s storage/celerybeat-schedule -l WARNING
```

## Dedicated owner instances

For a separate database, encryption root and backend per owner, the existing launcher remains available. Each new instance disables registration and has a private `storage/instances/NAME/.env`. Access via the generated NAME.localhost origin so cookies stay separate. Prefer this mode when users require independent infrastructure.

```bash
python instances.py create alice --port 3101
python instances.py create bob --port 3102
python instances.py check alice
python instances.py up alice
python instances.py up bob
python instances.py down alice
python instances.py down bob
```

Use `python instances.py local alice` for the SQLite alternative. Never share a production secrets mount across dedicated instances. Keep secrets out of chat, source control, frontend settings and logs.

## Checks

See [the report](REPORT.md) for test evidence and limitations. The live source test contacts only public ATS feeds. The Docker checks create temporary containers on ports 55432 and 16379 and need free disk space. Use an isolated development environment without production service variables.

```bash
python -m pip install pytest playwright ruff pip-audit
python -m playwright install --with-deps chromium
python -m pytest -q
ruff check backend scripts mcp_server instances.py setup_local.py
python scripts/browser_check.py
python -m scripts.check_isolation
python -m scripts.check_postgres
python -m scripts.check_redis
python -m scripts.check_sources
npm --prefix frontend audit
pip-audit
```

To explore sample data, start with `DEMO=true` in a separate local process without provider credentials. This uses disposable memory per browser. Do not enter personal information there.
