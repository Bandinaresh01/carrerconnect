# Connect CareerConnect to ChatGPT

FastAPI hosts the official MCP Python SDK v2 Streamable HTTP server at `/mcp`. This is a resource server. It requires an external OAuth issuer for remote ChatGPT use. See the [SDK ASGI guide](https://py.sdk.modelcontextprotocol.io/run/asgi/) and [authorization guide](https://py.sdk.modelcontextprotocol.io/run/authorization/).

## Local development

Start the [private app](../README.md). In Security Settings choose the least privilege needed, confirm your password and current MFA code if enabled, and generate an MCP token. The value appears once. Rotation, revocation, password reset or MFA activation invalidates the old value. Store it in a secret store. The legacy owner's MCP_TOKEN serves only the original workspace. APP_TOKEN cannot authenticate MCP.

In a trusted local client supporting custom headers, use Streamable HTTP at `http://localhost:3000/mcp` and supply Authorization with scheme Bearer and your MCP token. Test get_candidate_profile. Never paste secrets into prompts. Run the HTTP checks with the following command.

```bash
python -m pytest -q backend/tests/test_mcp.py backend/tests/test_oauth.py backend/tests/test_accounts.py
```

## Remote OAuth

1. Deploy at a persistent, reachable HTTPS origin. A local host or a Cloud preview requiring an interactive login cannot serve the connector. Keep the original Host and Authorization headers. Forward /mcp and /.well-known/* without body, query or token logging. Set BASE_URL to that origin without a trailing slash.
2. Use an authorization server with discovery, PKCE and supported client registration. Set its resource/audience to the exact HTTPS URL ending in /mcp. Register the redirect URL shown by ChatGPT. Issue short-lived ES256 or RS256 JWT access tokens with iss, sub, exp, iat, aud and space-separated scope claims. Require consent. Configure MCP_ISSUER, MCP_JWKS_URL and MCP_SUBJECT for the original owner's immutable subject. Restart to disable static connector tokens. Check `/.well-known/oauth-protected-resource/mcp`.
3. Verify each registered user's identity with the issuer, then bind its immutable subject using the operator CLI below inside the same deployment. Never accept a subject supplied by an unverified user. Unlink before changing issuers. Disable the grant at the identity provider when revoking access.

```bash
python -m scripts.manage_account member@example.org --subject 'verified-issuer-subject'
python -m scripts.manage_account member@example.org --unlink
```

4. In a ChatGPT workspace that permits custom MCP connectors, open Settings → Apps → Advanced settings and enable developer mode if required. Create a custom app with your HTTPS /mcp URL and OAuth. Enter registered client credentials in connector settings if required. Authorize as the corresponding user, refresh tools and enable the app in chat. Names, available scopes and write access depend on plan and administrator policy. Keep confirmations enabled.
5. Read back the profile and verify isolation with a second account before granting writes. Ask for Python openings near Hyderabad with the entry-level filter, then tailor a selected job by ID. Approve a private upload, then separately approve temporary sharing. Find imported company contacts and prepare a draft using the returned link ID. Review and send it yourself. Ask for application statistics.

| Permission | Additional tools |
|---|---|
| Read, required OAuth scope `careerconnect` | get_candidate_profile, get_job_details, get_resume_download_link, find_company_connections, generate_referral_message, get_invitation_queue, get_job_application_history, get_application_statistics |
| Write, add `careerconnect.write` | upload_master_resume, search_jobs, match_jobs_with_resume, tailor_resume, import_linkedin_connections, prepare_linkedin_invitation |
| Share, add `careerconnect.share` | All write tools plus upload_resume_to_google_drive, create_resume_short_link, revoke_resume_short_link |

Search persists listings. Use refresh=false to search stored records. Drive uploads require confirm_upload. The separate confirm_public flag grants a direct Drive link that survives short-link revocation. Keep it false for private sharing. create_resume_short_link requires approve and may also perform a private upload to the configured provider with separate confirm_upload. Revocation requires confirm. Clients must enforce real user consent before setting these flags. No tool sends a LinkedIn message or email.

Read tools can return candidate data, contacts and bearer links already included in queued messages. File imports use standard base64 up to 5 MiB decoded. If the client cannot pass files, use the dashboard. Download URLs require a signed-in browser. Remote MCP calls run synchronously within their tool transaction. Allow for provider latency. No live ChatGPT connection, plan entitlement, unlimited usage or bundled API credit is assumed.
