# Connecting ChatGPT

The FastAPI process also serves the official Python SDK v2 Streamable HTTP server at /mcp. Start it from the project root with the commands in ../README.md. See the [SDK ASGI guide](https://py.sdk.modelcontextprotocol.io/run/asgi/) and [authorization guide](https://py.sdk.modelcontextprotocol.io/run/authorization/).

## Private local testing

Use a client such as MCP Inspector that supports a custom Authorization header. Set transport to Streamable HTTP, URL to http://localhost:3000/mcp and Authorization to Bearer followed by the MCP_TOKEN value from .env. Never paste tokens into chat. APP_TOKEN does not authorize MCP. Test with get_candidate_profile. Run `python -m pytest -q backend/tests/test_mcp.py` for all 12 tools over HTTP.

## Remote OAuth

1. Host your own persistent single-user instance at an HTTPS origin. A ChatGPT connector needs a reachable URL. Localhost and an interactive Cloud sign-in proxy will not work. Preserve Host and Authorization, forward /.well-known/* and /mcp, disable request body and query logging. Rate-limit at the proxy. Set BASE_URL to that external origin without a trailing slash.
2. Use an OAuth authorization server with discovery, PKCE, and dynamic registration or a registered ChatGPT client. Configure its API resource/audience to BASE_URL/mcp and grant only the owner the careerconnect scope. Require consent. Allow the redirect URI displayed by the connector. Use signed RS256 or ES256 JWT access tokens including iss, sub, exp, iat, aud and space-delimited scope. Configure MCP_ISSUER (exact issuer), MCP_JWKS_URL and MCP_SUBJECT (the owner's immutable subject). Restart. This disables static bearer access. Inspect /.well-known/oauth-protected-resource/mcp. The app is the resource server, not an identity provider.
3. In a ChatGPT workspace that permits custom MCP apps, enable developer mode under Settings → Apps → Advanced settings, then create a custom app with the HTTPS /mcp endpoint and OAuth. Supply registered client credentials in the connector settings if required by your provider. Authorize as the owner, refresh the tool list and enable the app in chat. Labels and tool permissions vary by plan or administrator. Leave confirmations enabled for writes.
4. Try “Search my saved jobs for Python in Hyderabad, tailor a resume for the best fit, then ask before uploading.” Ask separately to share a file publicly. Review each tool call. The tool's confirmation flags rely on the calling client's approval UI. Download links require a signed-in dashboard browser. File tools accept base64, not ChatGPT attachment identifiers. If the client cannot pass binary content or hits a size limit, upload via the dashboard first.

An external OAuth provider, ChatGPT registration and consent are required for live use. Do not publish an unauthenticated proxy. Connector access shares returned fields with the chat. Treat all imported text as untrusted. No OpenAI API credits are included or required.
