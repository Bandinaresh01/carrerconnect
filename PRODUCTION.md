# Deployment and recovery

## Recommended deployment

Run one Linux VM with Docker Compose v2 on AWS EC2 or an equivalent host. Attach a managed PostgreSQL 16 database, private Redis-compatible service, encrypted backup volume, SMTP relay and either a private S3 bucket or per-user Google Drive. Expose only Caddy on ports 80 and 443. FastAPI serves the compiled dashboard, API and MCP on the internal network. The scheduler runs once, and workers may scale independently. The Compose file assumes no other clients can reach the app port. Restrict inbound access and proxy trust if changing that topology.

The example is a staging starting point with a single VM. It has no high-availability guarantee. Production deployment needs real DNS, service accounts and a secret delivery mechanism. No cloud resources were created.

## Prepare secrets and storage

1. Point a DNS name at the VM. Copy `deploy/.env.example` to `deploy/.env` and edit DOMAIN, RELEASE and the host mount paths. Keep only non-sensitive deployment metadata here. Use an immutable release tag for each build.
2. Use a managed secret agent or CSI mount to project one file per setting into SECRET_DIR on tmpfs. Allow only the container service UID to read it. File names match [.env.example](.env.example) and may be lowercase. Omit PRODUCTION and BASE_URL from the mount so Compose supplies them. **Never mount the development .env.** As an alternative on an IAM-enabled deployment, set CC_SECRET_ID on all four Python services to the name or ARN of an AWS Secrets Manager JSON object containing the same key/value pairs. Remove the redundant directory mounts and CC_SECRETS_DIR from that deployment. Grant GetSecretValue on only that secret.
3. Generate distinct high-entropy APP_TOKEN and MCP_TOKEN values and a Fernet TOKEN_KEY in your manager. For each bearer use at least 32 random bytes, URL-safe base64 encoded. For TOKEN_KEY use exactly 32 random bytes, URL-safe base64 encoded including padding. These are server secrets. Protect and back up the key independently. Rotating it without re-encrypting existing vault and TOTP records will break them. Store personal API and MCP secrets only in each user's password manager.
4. Supply DATABASE_URL in SQLAlchemy form `postgresql+psycopg://USER:PASSWORD@HOST:5432/career?sslmode=verify-full&sslrootcert=/run/cc/ca.pem` using URL-encoded credentials. Mount the CA. Use a database-specific non-superuser role with CREATE on the database and permission to manage the application's public tables and tenant schemas. Do not grant unrelated applications access. Use REDIS_URL pointing at a private authenticated broker, e.g. `rediss://USER:PASSWORD@HOST:6379/0?ssl_cert_reqs=required`. Require TLS and certificate validation at both services. Use a dedicated Redis namespace with persistence and no eviction.
5. Set SMTP_HOST, SMTP_PORT (587), MAIL_FROM and any SMTP_USER and SMTP_PASSWORD. The relay must support STARTTLS. Verify the sender domain and configure SPF, DKIM and DMARC. Set REGISTRATION=false until the signup launch. Set JOB_BOARDS explicitly, e.g. `greenhouse:stripe,lever:meesho`. Production startup rejects demo mode, missing mail/Redis/PostgreSQL settings and sensitive values sourced only from environment variables.
6. Project a separate backup account as `PG_SECRET_DIR/pg_service.conf` using [the example](deploy/pg_service.conf.example), plus its CA. Grant read access on existing and future schemas, tables and sequences. The postgres user in the backup image must read these files and write BACKUP_DIR. Use a private encrypted volume copied offsite with a retention policy. Match the backup client major version to the server.
7. Optional ClamAV scanning uses CLAMD_SOCKET. Bind-mount the live Unix socket directory into the app and workers with restricted permissions. Update definitions and set the INSTREAM limit above 5 MiB. When configured, failed scans or an unavailable scanner block imports. Without a socket, only structural and size checks run.

## Start, monitor and update

```bash
cp -n deploy/.env.example deploy/.env
# Edit the non-secret deployment metadata and provision the mounts first.
docker compose --env-file deploy/.env -f compose.production.yml config --quiet
docker compose --env-file deploy/.env -f compose.production.yml build
docker compose --env-file deploy/.env -f compose.production.yml up -d
docker compose --env-file deploy/.env -f compose.production.yml ps -a
docker compose --env-file deploy/.env -f compose.production.yml logs --tail 100 app worker beat backup
docker compose --env-file deploy/.env -f compose.production.yml exec app alembic current
docker compose --env-file deploy/.env -f compose.production.yml exec worker celery -A backend.app.worker:celery inspect ping
```

Caddy obtains and renews certificates for DOMAIN. Set SHORT_ORIGIN only if a second HTTPS host explicitly routes its /r/* path to the same backend. Otherwise links use the application domain. Keep access logging and request body capture disabled on all proxies. Monitor /health for a database query and /ready for database plus broker connectivity. The worker ping and backup freshness checks are separate. Health checks are signals for an external monitor. A Docker restart policy only handles process exits.

Route JSON log messages to a restricted log sink. Alert on 5xx and 429 spikes, latency, task_failed, account_mail_failed, schedule_error, no worker response, queued work older than ten minutes, disk consumption, database pool exhaustion and backups older than 26 hours. Do not collect URLs, cookies, tokens, email payloads or file contents. For critical error tracking, connect alerts to your operations provider and test delivery. A ready response cannot prove that an external provider accepts writes.

The one-shot migration job runs before app startup. Before each release take a backup, pause scheduling, drain workers, test the upgrade and restore against a clone, then deploy. Revert the image only with backward-compatible migrations. Otherwise restore the matching database and secrets to a new environment. Existing tenant tables mirror current SQLAlchemy metadata at provisioning. Future changes to those tables must include explicit schema-by-schema migrations for existing tenants. The current Alembic chain handles legacy owner data and control-plane tables.

## Recovery drill

The backup container produces a custom-format pg_dump every 24 hours and checks its table of contents before publishing it. For a manual drill with the matching PostgreSQL CLI installed, prepare a separate recovery service entry pointing to an empty isolated database and a role with DDL privileges.

```bash
export PGSERVICEFILE=/run/secrets/careerconnect-backup/pg_service.conf
export PGSERVICE=careerconnect
umask 077
pg_dump -Fc --no-owner --no-acl --file=career.dump
pg_restore --list career.dump > inventory.txt
export PGSERVICE=careerconnect_recovery
pg_restore --exit-on-error --single-transaction --no-owner --no-acl --dbname=service=careerconnect_recovery career.dump
psql -Atc 'SELECT version_num FROM alembic_version'
psql -Atc 'SELECT count(*) FROM accounts'
```

Reapply backup grants. Restore the matching encryption key, object versions, permissions and configuration separately. Start with a fresh broker, outbound work paused and no public traffic. Invalidate old sessions and tokens and reconcile deleted accounts, previously revoked links and pending external writes against post-backup records before reopening. Verify two test identities, document downloads, current schema head and private cloud reads. Only then switch traffic and re-enable workers. Measure recovery duration. Daily snapshots alone can lose up to a day of writes. Enable point-in-time recovery and object versioning for a tighter target. The PostgreSQL test covers a local dump and restore. It does not validate offsite retention or recovery time.

## Provider setup and costs

- **LinkedIn** requires the OpenID Connect product and a registered BASE_URL/api/linkedin/callback. Supply LINKEDIN_CLIENT_ID, LINKEDIN_CLIENT_SECRET and LINKEDIN_REDIRECT_URI through your managed configuration. Review [setup and approval limits](LINKEDIN.md).
- **Google** uses an OAuth web application with exact callbacks `BASE_URL/api/auth/callback` for sign-in and `BASE_URL/api/google/callback` for Drive and Gmail. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET. Enable the Drive and Gmail APIs, consent screen and test users. Request openid/email for sign-in, drive.file for app files, gmail.readonly for matching alerts and gmail.compose only for drafts. Gmail scopes may require review or an assessment before public use. Confirm refresh and revocation with test accounts. The app creates drafts only. Provider-side revocation is available in the user's Google account.
- **Storage** defaults to STORAGE_PROVIDER=drive. For S3 set STORAGE_PROVIDER=s3, S3_BUCKET and S3_REGION to the actual region. Grant the workload role restricted GetObject and PutObject permissions. Require bucket-level public access blocking, encryption and lifecycle rules. For R2 set S3_REGION=auto and S3_ENDPOINT to the HTTPS account endpoint. Supply credentials through the SDK's workload identity or a mounted AWS credentials file with AWS_SHARED_CREDENTIALS_FILE configured for app and workers. Test object ownership, expiry and deletion policies. Uploading an existing version reuses its saved object. Never change buckets under existing references without migrating the objects.
- **Discovery** accepts up to twelve public board targets per refresh including optional Adzuna. Use ADZUNA_ID and ADZUNA_KEY for the India API subject to its license, attribution and quotas. The optional legacy IMAP_HOST, IMAP_USER, IMAP_PASSWORD and IMAP_FOLDER apply only to the dedicated owner. Registered users authorize their own Gmail accounts.
- **Ranking** defaults to local. For Ollama configure AI_PROVIDER=ollama, OLLAMA_URL and OLLAMA_MODEL on a trusted internal network. For OpenAI configure AI_PROVIDER=openai, OPENAI_API_KEY and OPENAI_MODEL. Before enabling either for multiple users, disclose transmission of skills, project text and job excerpts and obtain appropriate consent. Provider failures fall back to local ranking.
- **Cost** depends on region, scale and provider. Local scoring and public feeds require no paid inference. Free tiers can limit compute hours, storage, retention, API requests, email volume and outbound bandwidth. Always-on workers, PostgreSQL, Redis, DNS, encrypted backups, SMTP, secret management, object storage/egress and Google verification can incur charges. OpenAI API usage is billed separately from ChatGPT. Confirm current quotas and set billing alerts before enabling scheduled work.
