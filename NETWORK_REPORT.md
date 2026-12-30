# CareerConnect AI · LinkedIn workspace release

## What changed

| Area | Previously | Now |
| --- | --- | --- |
| Jobs | Board refresh, resume scoring and expiry detection were available in Job Discovery. The LinkedIn tab offered external search and manual entry. | Find Jobs shows ranked workspace listings, source checks, skills, posting date, filters, bookmarks and company links. Saved Jobs retains expired records for reference. |
| Contacts | CSV import and simple title overlap | Company Intelligence ranks imported people for the selected opening, explains points, and lets the owner enter known technical domains, years and verification dates. |
| Referrals | Short notes and a pending or sent queue | Users can prepare up to 25 drafts together and review each individually. The same history and status controls appear under Connection Requests and Invitation Queue. |
| Analytics | Overall totals and employer application counts | Companies compares openings, skill matches, imported people, recruiting contacts, drafts, confirmed invitations and submitted applications by normalized company name. |

## Walkthrough

1. Review your resume under **My Profile**. Open **LinkedIn → Find Jobs → Refresh boards**. Use a role and location, or leave both empty to use saved location preferences. The remaining filters narrow the listings already in your workspace. Add an individual LinkedIn posting using its specific job URL and description.
2. Import your own **Connections.csv** under **My Connections**. Only use records you have permission to process. Open a job's **Company intelligence** view. Select a role and expand a person's score. Use **Edit contact evidence** only for information you can substantiate. Changing the role or employer on reimport clears role-specific evidence.
3. Select contacts and choose **Prepare drafts**. A draft may contain an existing active short link for that job. Anyone holding a working link can access the shared resume. Check the recipient, facts and link before marking the message ready. No upload or share is created automatically.
4. Copy the reviewed message and open the profile. Use LinkedIn's own controls to message an existing connection or invite an eligible person. Mark the outcome manually. Opening the profile records a handoff attempt only. The app cannot determine whether LinkedIn loaded or whether the recipient saw a message.
5. Record an application in **Application Tracker** and compare progress on **Companies**.

## Reading the numbers

- Openings are non-expired records, including unverified user entries. Sample fixtures are excluded. A failed or empty refresh does not close a job. Supported employer boards mark missing URLs expired on successful non-empty full-board checks. Manual entries, alerts and search-only sources require independent verification.
- Freshness uses UTC calendar days since the source posting date. Missing and future dates do not pass a freshness filter. Fresher looks for zero requested years or entry-level wording without an explicit years requirement. The 0–2 filter also includes one or two years as a minimum. Check descriptions for ambiguous requirements.
- The existing resume score uses skills, education, experience, projects, role and location. Recommendations sort by score, then recency. The company skill-match count requires at least one listed skill backed by the profile. Repeated Applied events count once per job, even after the opening expires.
- Company grouping uses normalized source names and common legal suffixes. Similar employer names can collide. Locations and common skills reflect the listings in this account. Contact totals measure imported matches only. The connection date and import date never establish current employment.
- Job-specific contact ordering prioritizes relevant recruiting titles, engineering managers, technical leads, senior engineers and then other contacts. Within each group, higher evidence points rank first. Company contributes 25, function up to 15, shared domain up to 15, reported experience up to 5, title seniority up to 20 and recruiting relevance up to 20. These points are a sorting aid. They do not establish responsibility for a requisition, employment history or likelihood of a referral.
- Unsent drafts include Draft, Ready and Opened. Confirmed invitations include Sent, Accepted and Declined. Each transition is recorded. A previously reviewed note can be marked sent without opening the profile again. Bulk and MCP drafts require individual approval.

## Scoring reference

| Evidence | Points |
| --- | --- |
| Same normalized employer | 25 |
| Matching function or technical alignment | 15 |
| Job domain or skill overlap | 5 per shared term and 5 more per matching resume skill, capped at 15 |
| User-supplied experience | 1 per year, capped at 5 |
| Title-based seniority | 20 for manager, 15 for lead, 10 for senior engineer |
| Recruitment | 20 for aligned recruiter, 5 for other identifiable recruiters |

Unknown experience contributes zero points. The score compares people within a priority group. It is independent of the job match percentage.

## Engineering and permissions

FastAPI uses the existing authenticated SQLAlchemy tenant session for all new operations. Contact evidence and invitation history extend existing JSON fields. No DDL change is needed for this enhancement. Existing Pending records display as Ready. The legacy manual submission response retains Pending for compatibility and also returns the Ready stage.

| API | Purpose |
| --- | --- |
| GET /api/linkedin/discovery | Ordered job IDs with posting age and experience flags for the current workspace |
| GET /api/linkedin/companies | Company metrics and ordered opening IDs |
| GET /api/contacts?job_id=… | Job-specific matches and evidence points, paginated with offset and limit |
| PUT /api/contacts/{id}/evidence | User-supplied domain, years and verified_on date |
| POST /api/queue/drafts | Prepare one batch from job_id and contact_ids |
| POST /api/queue/{key}/transition | Review one draft or record a handoff or confirmed outcome |

The existing MCP tool find_company_connections accepts an optional job_id. When Ollama is configured, bulk preparation can reorder existing matched skills once per job batch. Python selects a supported skill, validates the final note and enforces 200 Unicode characters. Deterministic scoring and templates remain available without a model.

[LinkedIn setup](LINKEDIN.md) covers client credentials, redirect registration and OpenID Connect approval. Standard sign-in does not grant job feeds, people search, invitation sending, messaging or outcome access. These require separate written authorization and product permissions where offered. No scraping, automated invitation sending or live member interaction is part of the workflow. Existing board, storage and optional model configuration is documented in the [installation guide](README.md).

## Verification

All 60 backend tests, TypeScript production build, Ruff, Alembic comparison and local Chromium journey passed. Browser coverage includes the six LinkedIn tabs, employer navigation, contact edits, manual review, the character limit, confirmed outcomes and mobile overflow checks. An isolated PostgreSQL 16 run checked schema routing, analytics and conflicting attempts to confirm the same invitation. Only one sent event was recorded. A separate review race allowed one approval, refused the duplicate and blocked access from a second tenant with identical local job and contact IDs. A preview refresh capped at 10 openings returned 10 active listings across Stripe on Greenhouse and Meesho on Lever. No sample employees or applications entered the company totals. All employee fixtures stayed in test or sample workspaces.

LinkedIn OAuth and Ollama tests use controlled responses. Live credentials, an approved partner product and a production rollout were outside the verification environment. Review the existing [deployment assessment](REPORT.md) before public release.
