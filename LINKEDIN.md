# LinkedIn in CareerConnect AI

Open **LinkedIn** in the sidebar. Search links, saved jobs, resume matching and manual outreach work independently of OAuth. The temporary demo disables account linking and uses disposable data. Use the private installation for real accounts.

## Configure sign-in and profile access

1. Sign in at [LinkedIn Developers](https://www.linkedin.com/developers/apps). Create or select your organization’s app. Complete any required Page verification, branding and privacy policy steps. Request **Sign In with LinkedIn using OpenID Connect** under Products. Wait until the app has the required scopes.
2. Register the exact authorized redirect URL under Auth. The callback is the public CareerConnect origin followed by `/api/linkedin/callback`. Match scheme, hostname, port, path and trailing slash exactly. Use HTTPS outside loopback. If your app requires HTTPS for development, use a dedicated private staging domain.
3. For local development, add the values below to the server's private .env. Keep existing database settings, APP_TOKEN, MCP_TOKEN and TOKEN_KEY. Replace the two credential placeholders with values from the developer portal. Never put these values in VITE variables, source control or chat.

```dotenv
BASE_URL=http://localhost:3000
LINKEDIN_CLIENT_ID=replace_with_client_id
LINKEDIN_CLIENT_SECRET=replace_with_client_secret
LINKEDIN_REDIRECT_URI=http://localhost:3000/api/linkedin/callback
```

Use an empty ID and secret to disable OAuth. If a redirect URI is set, the application checks it against BASE_URL on startup. In production supply the settings through the managed secret source in [the deployment guide](PRODUCTION.md). Use a different app for staging if possible. Changing the client ID changes the identity namespace. Disconnect and relink accounts when migrating to a new app. For dedicated instances register each callback and use a dedicated HTTPS origin.

4. Back up the database first. Follow the [installation guide](README.md) on a fresh checkout. For an existing private installation, stop the previous local process, activate its environment, then run the following from the repository root.

```bash
python -m pip install -r backend/requirements.txt
alembic upgrade head
alembic check
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 3000 --no-access-log
```

For Docker use `docker compose up --build -d` instead. Open the exact BASE_URL in your browser. For OAuth use the built dashboard on the same origin as the API. Migration 3ac29961ae7f creates two control tables, linkedin_identities and linkedin_flows. Existing workspace tables remain intact.

5. Sign in to an existing verified CareerConnect account. Choose **Connect LinkedIn** from the dashboard, then approve the redirect from the LinkedIn page. Review the requested scopes and authorize on LinkedIn. Verify your name and any authorized email. Use **Refresh profile** to recheck access.
6. Sign out and select **Sign in with LinkedIn**. Complete the existing authenticator or recovery step if enabled. The first sign-in requires a previously linked account. Email equality never binds an account. The legacy owner can connect for profile display and continues to sign in with the owner token.
7. **Disconnect** deletes the encrypted local grant, identity binding and pending sign-in proofs. You can additionally revoke the app from LinkedIn’s permitted services settings. Saved jobs, imported contacts and drafts remain until removed from the workspace. Sign out of active CareerConnect sessions separately. If access expires or LinkedIn denies it, reconnect. This integration does not assume approval for programmatic refresh tokens.

## Job search and networking

The [workspace guide](NETWORK_REPORT.md) covers employer analytics, job-specific professional matching, status transitions, API routes and verification.

| Action | How it works |
|---|---|
| Find Jobs | Refresh configured employer boards for in-app cards. In the external LinkedIn search form, title, skills and company become search keywords. Location, experience and workplace are passed as LinkedIn website filters. LinkedIn controls results and may change or ignore website filters. Confirm filters on its results page. |
| Save job | Copy the selected listing URL and enter its title, employer, location and description. A URL containing a numeric job ID is required. Tracking parameters are removed. Saving the same ID updates the locally entered details and bookmarks it. The original listing opens on LinkedIn for review and application. |
| AI Job Recommendations | Ranks non-expired workspace listings from public boards, manual entries and supported alerts. Uses the existing six-factor resume scorer, shows missing skills and suggests evidence to emphasize. No model-generated qualifications or live LinkedIn recommendations are implied. Manual and alert listings remain unverified. |
| Find Recruiters and Find Connections | Search people on LinkedIn or select a matching contact from your own imported CSV. The external search link includes search terms, the selected company when applicable and the recruiter keyword in recruiter mode. Imported connections are existing contacts, so use Message on LinkedIn if you are already connected. |
| Connection Requests | Paste a profile URL, select a target role and generate or edit a note. The server enforces a 200-character limit. Copy the note and choose Send Connection Request to open the profile. You decide whether to send on LinkedIn. Mark as sent manually. LinkedIn controls invitation availability, note limits and acceptance. |

LinkedIn identity permissions provide neither a job feed nor access to arbitrary profiles, connection graphs, invitations, messaging or acceptance status. Those require separate approved products and contractual permissions where offered. No automatic submission, scraping or private endpoints are used. No partner adapter is enabled by these credentials.

## Implementation and validation

The backend uses the [official OpenID Connect metadata](https://www.linkedin.com/oauth/.well-known/openid-configuration) and [LinkedIn sign-in documentation](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2). It requests openid, profile and email. OAuth state is browser-bound, single-use and valid for ten minutes. Linking also checks the originating session. The server verifies the ID token signature using LinkedIn's public keys, checks issuer, audience and expiry, then matches the UserInfo subject. An account-specific key encrypts the grant and cached profile. Login proofs expire after three minutes. Only selected profile fields and connection status reach the browser. Keep raw query strings, tokens and headers out of proxy logs.

| Backend routes | Purpose |
|---|---|
| POST /api/linkedin/connect and GET /api/linkedin/callback | Link from an authenticated browser and handle the registered redirect |
| GET /api/linkedin/profile and POST /api/linkedin/refresh or /api/linkedin/disconnect | Read, refresh or remove the user's connection |
| POST /api/auth/linkedin/start and /api/auth/linkedin/finish | Start and complete linked sign-in with existing MFA policy |
| POST /api/linkedin/jobs, /api/linkedin/outreach and /api/linkedin/invitations | Save a listing, generate a draft and queue a manual request |
| POST /api/queue/{key}/sent | Record user confirmation only |

```bash
python -m pytest -q backend/tests/test_linkedin.py
python scripts/browser_check.py
```

Automated checks use signed test tokens, simulated LinkedIn responses and a temporary browser workspace. They do not contact actual members. For live acceptance, verify consent, refusal, reconnect, MFA, disconnect and isolation across two registered accounts. Confirm the search links on LinkedIn and review any invitation manually.
