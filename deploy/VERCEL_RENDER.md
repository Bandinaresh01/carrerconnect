# Vercel + Render deployment

CareerConnect is deployed as a React/Vite static frontend on Vercel and a FastAPI API on Render. Keep the existing application workflow; do not commit real credentials.

## 1. Deploy the backend on Render

1. In Render, create a Blueprint from this repository and select render.yaml.
2. Review the PostgreSQL, Redis, web service, worker and beat resources and their plan costs before applying. The Blueprint uses the Singapore region.
3. In the careerconnect-api web service, set BASE_URL to the final Vercel origin (for example https://your-project.vercel.app) with no trailing slash. Set CORS_ALLOWED_ORIGINS to the same origin. The Vercel rewrite proxies API requests through the frontend origin, so this CORS value is mainly an explicit allow-list for supported direct API calls.
4. Set SMTP_HOST, SMTP_USER, and MAIL_FROM. Production mode requires a working SMTP relay and Redis. Configure the same values on the worker service; set SMTP password as a secret file.
5. Add Render Secret Files to the web service and both worker services. Set CC_SECRETS_DIR=/etc/secrets. Create files with these exact names (lowercase):
   - Required: app_token, mcp_token, token_key, smtp_password
   - Optional integrations, only if enabled: google_client_secret, linkedin_client_secret, openai_api_key, adzuna_key, imap_password
   - If you configure a secret through a file, use the same file on every service that needs that setting.
6. Generate independent values for the three core secrets. Do this locally in a private terminal; paste each output directly into its matching Render Secret File. Never commit these values or put them in Vercel:
   - app_token: python -c "import secrets; print(secrets.token_urlsafe(48))"
   - mcp_token: run the same command again to get a different value.
   - token_key: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
7. Confirm the internal PostgreSQL URL is available to all three services and Redis is reachable. The app normalizes Render's standard PostgreSQL URL to the psycopg SQLAlchemy scheme.
8. Deploy and verify https://YOUR-RENDER-HOST/health returns {"ok":true}. /ready also checks Redis.

Important: Render secret files are not automatically shared between separate services. Add the same required files separately to the API, worker and beat services. The web service and workers must use the same database, Redis broker, application token and encryption key. Do not regenerate keys after users or encrypted integrations exist.

## 2. Deploy the frontend on Vercel

1. Import Bandinaresh01/carrerconnect into Vercel.
2. Keep the project root as the repository root (not frontend), because vercel.json builds the frontend subfolder and contains API rewrites.
3. Use the deploy/vercel-render branch until the deployment is verified.
4. After Render creates the backend, edit vercel.json: replace every occurrence of REPLACE-WITH-RENDER-SERVICE with the Render service hostname only (for example careerconnect-api, not a URL and not a trailing slash).
5. Commit that URL-only change. Vercel should use the Vite framework, npm --prefix frontend ci, npm --prefix frontend run build, and output directory frontend/dist; these are already configured in vercel.json.
6. Keep VITE_API_BASE_URL empty when using the same-origin rewrites. This preserves browser session cookies and OAuth callback paths on the Vercel domain. Do not set API secrets in Vercel.
7. Set Render BASE_URL and CORS_ALLOWED_ORIGINS to the final Vercel production origin. Add that exact origin to Google/LinkedIn OAuth redirect allow-lists if those integrations are enabled; callbacks use /api/auth/callback and /api/linkedin/callback on the Vercel domain and are forwarded by the rewrites.

## 3. Environment and security

- .env.example and frontend/.env.example are templates only. Copy them locally for development; never fill them with production secrets or commit a real .env.
- Production settings are supplied through Render environment variables and Render Secret Files. The code requires APP_TOKEN, MCP_TOKEN, and TOKEN_KEY to come from the secret directory in production.
- Keep Vercel environment variables free of backend credentials. The public frontend only needs the same-origin proxy.
- Do not enable Google, LinkedIn, OpenAI, Adzuna, IMAP, or cloud-storage integrations until their provider credentials and callback URLs have been configured and tested.
- The app's persistent uploads and generated files must use a supported cloud storage integration; Render's local filesystem is ephemeral. Do not rely on local files for durable user resumes.
- Review Render's current pricing and resource limits before creating the Blueprint. PostgreSQL, Redis and always-on workers may incur charges.

## 4. Smoke tests

After both deployments are live:

1. Open the Vercel site and check that /health responds through the proxy.
2. Register a test account and verify the email arrives through SMTP.
3. Sign in, upload a small test resume, and verify profile parsing.
4. Test job discovery, resume generation, tracker updates, and sign-out.
5. Test Google/LinkedIn only after provider callback URLs are registered.
6. Check Render logs for startup, migration, Redis and SMTP errors. Do not paste secrets or private resume data into logs or support tickets.

The repository changes prepare deployment; they do not create Render/Vercel resources or publish a live URL. Complete the dashboard steps above, then update the Vercel rewrite host with the actual Render hostname.
