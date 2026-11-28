# Contract Lens: Contract Review and Approval Agent V3.1

**Language:** [简体中文](README.md) | English

[README](README.en.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)

A local web application for enterprise contract review. It parses contracts, extracts key fields and clauses, checks configurable rules, locates risks, supports legal assignment and multi-level human approval, compares revisions, exports reports, and records a complete audit trail.

This system is a review assistant. It does not replace a lawyer, issue automatic legal conclusions, approve contracts automatically, or modify the original source file.

## V3.1 Scope

- PDF and DOCX parsing with page and clause references.
- Automatic OCR for scanned PDFs, including page-level confidence and low-confidence warnings.
- Support for NDAs, procurement contracts, and service contracts.
- Extraction of contract type, parties, amount, effective date, expiry date, payment terms, auto-renewal, notice period, liability cap, governing law, and related fields.
- Eight configurable NDA rules and nine configurable rules each for procurement and service contracts.
- Risk severity, source quotation, page, explanation, remediation suggestion, and accountable approval role.
- Real account/password login with scrypt password hashing, database-backed sessions, and HttpOnly cookies.
- Five roles: submitter, legal reviewer, legal lead, finance, and administrator.
- Server-side authorization. Submitters cannot approve their own contracts.
- Legal assignment, approval deadlines, multi-level approval, return-for-revision, and resubmission.
- In-app notifications, read state, legal-lead/admin reminders, and real-time SSE updates.
- Revision review and cross-version risk-disposition inheritance.
- Review report and revision memo export in PDF and DOCX formats.
- Asynchronous processing jobs with progress, errors, retry, stale-task recovery, and Redis/RQ support.
- Inline, background-thread, and Redis queue task modes.
- Alembic migrations and a V1 SQLite import utility.
- Versioned rule-set drafts, historical-contract simulation, publication, archival, and immutable published snapshots.
- A 201-case synthetic redacted regression set with field and risk metrics.
- MinerU-inspired frontend, persistent light/dark themes, and a GitHub repository link.
- Revision upload is blocked during active approval, and risk dispositions are frozen after final approval or rejection.
- Corrupt-file cleanup, upload-size limits, PDF/DOCX resource limits, and OCR process timeouts.
- Background processing state refresh without manual page reload.
- OIDC Authorization Code + PKCE and SAML SP login with enterprise role-claim mapping.
- Persistent login throttling, strong-password policy, one-time reset tokens, SMTP reset delivery, CSRF protection, and device session management.
- Production enforcement for Secure Cookies, `APP_SECRET`, metrics credentials, debug reset-token exposure, and runtime schema creation.
- Server-side contract pagination, filtering, and PostgreSQL full-text search.
- Admin-configurable approval templates, same-role transfer, deadline reminders, and escalation.
- SSE notifications and Nginx streaming proxy configuration.
- Prometheus metrics for HTTP traffic, processing jobs, OCR, rule findings, queues, and pending approvals, plus alert rules.
- Import and validation workflow for legally authorized real-contract evaluation data, including PII checks and per-contract-type metrics.

## Architecture

```text
React + Vite
      |
      v
FastAPI API
      |
      v
Authentication + Permission Guard
      |
      v
Application Services
  Contract / Approval / Notification / Report / RuleSet
      |
      v
Workflow + Task Queue
  ReviewAgent / ProcessingJob / Redis RQ
      |
      +--> PDF + DOCX parsers
      +--> RapidOCR
      +--> extraction + evidence retrieval
      +--> versioned rules + comparison
      +--> report generation
      |
      v
PostgreSQL 16 / SQLite
Redis
Local File Storage
```

Backend modules:

- `backend/app/auth/`: passwords, sessions, login throttling, SSO, and authorization.
- `backend/app/api/`: authentication, contracts, approvals, notifications, rules, audit, evaluation, and metrics endpoints.
- `backend/app/application/`: contract, approval, notification, report, workflow, and scheduling services.
- `backend/app/tasks/`: asynchronous task execution and RQ/thread runners.
- `backend/app/parsers/`: PDF, DOCX, and OCR processing.
- `backend/app/retrieval/`: field extraction and evidence localization.
- `backend/app/rules/`: default rules and deterministic checkers.
- `backend/app/services/`: seed data, rule-set versions, evaluation, redaction validation, and metrics.
- `backend/migrations/`: Alembic migrations.
- `backend/evaluation/`: synthetic baselines, redacted samples, and regression thresholds.
- `deploy/`: Prometheus scraping and alert-rule configuration.

## Local Development

Install dependencies from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-dev.txt

cd frontend
npm ci
npm run build
cd ..
```

Start the API with FastAPI serving the frontend build:

```powershell
$env:PYTHONPATH = "backend"
$env:TASK_MODE = "inline"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

The default local database is `data/contract_review_v2.db`. Uploaded source files are stored under `data/uploads/`, and generated exports under `data/exports/`.

### Separate Frontend and Backend

Terminal 1:

```powershell
$env:PYTHONPATH = "backend"
$env:TASK_MODE = "thread"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Terminal 2:

```powershell
cd frontend
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173).

## Demo Accounts

All demo accounts use `Demo123!`. Demo users and sample contracts are created only outside production.

`Demo123!` is for local demonstrations only. Password changes and resets enforce a 12-character minimum, uppercase/lowercase letters, numbers, special characters, and reject the user's email prefix or name.

| Role | Email | Capabilities |
| --- | --- | --- |
| Submitter | `submitter@example.local` | Upload, view owned contracts, revise, and submit for approval |
| Legal | `legal@example.local` | Review assigned contracts, manage risks, and perform legal approval |
| Legal lead | `lead@example.local` | Assign legal reviewers, remind, perform final approval, and view global audit |
| Finance | `finance@example.local` | Handle finance approval steps for high-value contracts |
| Administrator | `admin@example.local` | View all contracts, govern rules and templates, inspect audit, and run evaluations |

## Multi-Level Approval

The seeded approval templates use deterministic routes:

- Standard contracts: legal review.
- High-risk contracts: legal review, then legal lead.
- Procurement or service contracts at or above 500,000: legal, finance, then legal lead.

Every approval step validates the current role, assignee, step state, and contract owner. Frontend changes cannot bypass these controls.

Administrators can maintain templates visually on the Approval Workflow page without editing JSON. Templates match by contract type, risk, and amount. Approval groups include Legal, Finance, and Legal Lead. A step can specify a named assignee, processing deadline, and escalation owner. Administrators can run an unsaved template against historical contracts before saving to see whether it would be selected or shadowed by a higher-priority template.

An approver may transfer an active step to another active user in the same role group. The system records the previous assignee, sends notifications, and writes an audit event. Overdue pending steps are reminded and escalated by the scheduler. Deduplication keys prevent repeated scheduler scans from creating duplicate notifications.

## Enterprise Identity and Security

Local password login remains available for offline demonstrations. Enterprise deployments can enable OIDC or SAML:

```text
OIDC_ENABLED=true
OIDC_ISSUER=https://idp.example.com
OIDC_CLIENT_ID=contract-review
OIDC_CLIENT_SECRET=...
OIDC_REDIRECT_URL=https://contract-review.example.com/api/auth/sso/oidc/callback
OIDC_ROLE_CLAIM=roles
OIDC_ROLE_MAPPING={"legal_group":"legal","lead_group":"legal_lead"}
```

OIDC uses Authorization Code + PKCE and validates issuer, audience, JWT signature, expiration, and nonce. SAML SP metadata is available at:

```text
GET /api/auth/sso/saml/metadata
```

Relevant SAML settings include `SAML_IDP_ENTITY_ID`, `SAML_IDP_SSO_URL`, `SAML_IDP_X509_CERT`, and `SAML_ACS_URL`.

Security boundaries:

- Login failures are persisted and throttled by account and IP within a configured window.
- Authenticated mutating endpoints require `X-CSRF-Token`; SSO callbacks use state or RelayState protection.
- The session cookie is HttpOnly. The CSRF cookie is readable by JavaScript and sent back in a request header.
- Production enables Secure cookies. Startup rejects a default `APP_SECRET`, `AUTO_CREATE_SCHEMA=true`, or `PASSWORD_RESET_EXPOSE_TOKEN=true`.
- The Login Devices page lists active sessions and supports revoking the current device, other devices, or all sessions.
- Password reset supports SMTP delivery. Development may expose one-time reset tokens. Production must either configure SMTP (`SMTP_HOST`, `SMTP_FROM`, and related settings) or explicitly set `PASSWORD_RESET_ENABLED=false`.
- User directory responses expose only the minimal identity fields needed for assignment and transfer. Email addresses are not returned to every authenticated user.

## Contract Search and Pagination

The contract workspace uses a server-side paged endpoint instead of transferring every contract and full text to the browser:

```text
GET /api/contracts/search?page=1&page_size=20&q=confidential&status=PENDING_REVIEW
    &contract_type=NDA&risk_level=HIGH&counterparty=Example
    &amount_min=100000&amount_max=1000000
```

PostgreSQL uses a GIN index over `to_tsvector('simple', search_text)`. Substring search remains available through `ILIKE` for languages where the simple tokenizer does not segment continuous text. `/api/contracts/summary` returns total and status/risk counts for dashboard and queue badges.

The legacy contract-list endpoint is capped for compatibility. New clients should use `/api/contracts/search`.

## Real-Time Notifications

`GET /api/notifications/stream` returns an SSE stream with the latest notifications, unread count, and heartbeat. The frontend reconnects automatically through `EventSource`. Nginx disables proxy buffering for this route and extends the read timeout.

SSE currently polls the database every four seconds. This is acceptable for a single-instance MVP. High-scale deployments can replace the poll with Redis Pub/Sub or another message bus without changing the API contract.

## Observability

When metrics are enabled:

```text
GET /api/metrics
Authorization: Bearer <METRICS_TOKEN>
```

Metrics include:

- HTTP request counts and durations.
- Contract task success/failure counts and durations.
- OCR durations, timeouts, and worker errors.
- Rule finding counts.
- Processing queue length and pending approval steps.

Prometheus configuration is in `deploy/prometheus.yml`, and alert rules are in `deploy/alert-rules.yml`. Docker Compose includes Prometheus at [http://127.0.0.1:9090](http://127.0.0.1:9090).

Production startup requires `METRICS_TOKEN` when metrics are enabled. Metrics credentials are accepted only through the Authorization header.

## Risk Inheritance

A revised contract is parsed and checked again. When the same rule fires and normalized quote similarity meets the threshold, the new finding inherits:

- The previous risk status.
- The disposition note.
- The disposition owner.
- The source risk and version IDs.

When the underlying evidence changes materially, the finding returns to the open state.

## OCR

PDFs are first processed with PyMuPDF text extraction. Pages with insufficient text are rendered and sent to RapidOCR. The system records:

- Parse mode: `PDF_TEXT`, `PDF_MIXED`, or `PDF_OCR`.
- OCR page count.
- Average OCR confidence.
- Page-level OCR and low-confidence markers.
- OCR failures and parse warnings.

OCR is controlled by:

```text
OCR_ENABLED=true
OCR_MIN_CHARS_PER_PAGE=20
OCR_TIMEOUT_SECONDS=180
OCR_WORKER_CONCURRENCY=1
```

One child process handles all requested pages for a document, loading the OCR model once. `OCR_TIMEOUT_SECONDS` and the overall `TASK_TIMEOUT_SECONDS` are both enforced. A timeout hard-terminates the worker. The default global OCR worker concurrency is one.

## Asynchronous Tasks

`TASK_MODE` supports:

- `inline`: synchronous processing for tests.
- `thread`: local background threads for a single-machine demo.
- `redis`: Redis + RQ for Docker Compose and multi-process deployments.

`TASK_DELAY_SECONDS` defaults to `0` and is intended only for demonstrations or tests that need to observe asynchronous states.

Uploads first create the contract, version, and `ProcessingJob`, then enqueue the job. Failed jobs retain the source file, error, and attempt count and can be retried from the contract page.

The API periodically scans jobs that remain in `QUEUED`, `PARSING`, `EXTRACTING`, `OCR`, or `CHECKING` beyond `TASK_REQUEUE_AFTER_SECONDS`, atomically claims them, and re-enqueues them. Redis AOF persistence reduces the risk of message loss across restarts.

## Docker Compose

```powershell
docker compose up --build
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

Compose includes:

- PostgreSQL 16.
- Redis 7.
- A persistent Redis AOF volume.
- The FastAPI API.
- An RQ worker.
- Nginx serving the frontend and proxying `/api`.
- Prometheus metrics and contract-review alerts.
- Persistent PostgreSQL and contract-file volumes.

The API container runs `alembic upgrade head` before starting.

## Database Migrations

Local SQLite:

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\alembic.exe upgrade head
```

Relative SQLite paths are resolved to the repository's `data/` directory, so migrations target the same database used by the application. Development may use `AUTO_CREATE_SCHEMA=true`; production must disable it and rely on Alembic only.

New PostgreSQL database:

```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
..\.venv\Scripts\alembic.exe upgrade head
```

After migration, bootstrap the first administrator, default approval templates, and root rule sets from the repository root:

```powershell
$env:PYTHONPATH = "backend"
$env:BOOTSTRAP_ADMIN_EMAIL = "admin@company.example"
$env:BOOTSTRAP_ADMIN_NAME = "Enterprise Administrator"
$env:BOOTSTRAP_ADMIN_PASSWORD = "<at least 12 characters>"
.\.venv\Scripts\python.exe -m scripts.bootstrap_production
```

The bootstrap command can be rerun safely. It reuses a valid existing administrator and does not create demo users or sample contracts.

Import a V1 SQLite database into a new V3 PostgreSQL database from the repository root:

```powershell
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
.\.venv\Scripts\python.exe -m scripts.import_v1_sqlite .\data\contract_review.db
```

The import creates V3 tables and copies users, rules, contracts, versions, risks, approvals, and audit events. The target database must be empty.

## Review Reports and Revision Memos

The contract detail page can export:

- Review report PDF.
- Review report DOCX.
- Revision memo PDF.
- Revision memo DOCX.

Reports include fields, source quotations, pages, suggestions, risk dispositions, and human approvals. Revision memos include field, clause, and risk changes. Every export writes an audit event.

## Versioned Rule Sets

Rule sets are maintained per contract type:

- `DRAFT`: editable draft.
- `TESTING`: simulation completed and eligible for publication.
- `PUBLISHED`: active production snapshot.
- `ARCHIVED`: retained historical snapshot.

Publication requires a historical-contract simulation. Each contract version stores its `rule_set_version_id`, so later rule changes do not rewrite historical results.

## Offline Evaluation

Built-in datasets:

- `backend/evaluation/baseline.json`: four fast baseline cases.
- `backend/evaluation/pilot-redacted-200.json`: 201 NDA, procurement, and service samples.

Run from the repository root:

```powershell
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///./backend/data/evaluation.db"
.\.venv\Scripts\python.exe -m scripts.run_evaluation
```

The administrator Evaluation page runs the 201-case set by default. Metrics include:

- Field accuracy.
- Risk precision, recall, F1, and false-positive rate.
- Exact-case match rate.
- Severity accuracy.
- Clause and evidence localization accuracy.
- True negatives and metrics grouped by contract type.
- Regression threshold checks and a CI-friendly exit code.

### Legally Authorized Real Redacted Contracts

The 201 built-in cases are **synthetic redacted regression data**. They are not customer contracts and do not prove generalization on real contracts. Real evaluation data must have documented authorization and a completed redaction review before import:

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\python.exe -m scripts.import_real_evaluation .\evaluation\real-redacted\manifest.json
..\.venv\Scripts\python.exe -m scripts.validate_real_evaluation .\evaluation\real-redacted-approved.json
```

See `backend/evaluation/real-redacted/README.md` for the manifest and data requirements. The importer validates authorization, consent, redaction confirmation, case count, field/risk labels, and rejects obvious unredacted phone numbers, national IDs, bank cards, tax identifiers, and personal email addresses. Generated real-data files are ignored by `.gitignore`.

## Tests

Backend tests from the repository root:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q --basetemp=.pytest-tmp
```

The current backend suite contains 58 tests covering persistent login throttling, strong passwords, password reset with a uniform response and background SMTP delivery, CSRF, production boundaries, production administrator bootstrap, demo-data boundaries, Secure Cookies, device sessions, expired SSE sessions, OIDC PKCE, SAML default roles, minimal user directories, header-based metrics authentication, a frozen migration baseline, pagination/full-text search, visual approval templates and match preview, legal-transfer visibility, escalation, risk permissions, stale-job requeue, enqueue failure recovery, real-data import and redaction validation, asynchronous processing, OCR, multi-level approval, risk inheritance, reports, rule sets, and the 201-case synthetic regression set.

Frontend build:

```powershell
cd frontend
npm run build
```

Browser smoke test:

```powershell
cd frontend
$env:APP_URL = "http://127.0.0.1:3344"
npm run smoke:ui
```

The browser test covers login, SSE notifications, contract review, server pagination, device sessions, report downloads, multi-level approval, approval templates, rule governance, evaluation, responsive layout, horizontal overflow, and browser runtime errors. Screenshots are written to `screenshots/`.

## Assumptions and Boundaries

1. Local development defaults to SQLite. Production uses PostgreSQL 16. SQLite is for tests and single-machine demonstrations.
2. OpenAI or another external LLM is not integrated. Field extraction and risk checks are deterministic and explainable for offline use and regression testing.
3. RapidOCR runs locally. Contract files are not sent to a third-party OCR service.
4. The current 201-case evaluation set is synthetic redacted legal text. No customer contracts are included.
5. Rules are a V3 pilot baseline and are not legal advice. Enterprise legal teams must approve local rules, thresholds, and approval routes.
6. OIDC and SAML code paths are implemented, but no production IdP, certificate rotation, deprovisioning, or SCIM integration is included. Validate against the target IdP sandbox before rollout.
7. Password reset tokens are persisted and one-time-use. Production can deliver them through SMTP or explicitly disable password reset.
8. Login throttling is database-backed and works across processes sharing a database. High-volume deployments should also use a WAF or API gateway.
9. The approval scheduler uses database row locking and `SKIP LOCKED`. Production multi-instance deployments should still consider running the scheduler separately.
10. SSE uses short database polling and is suitable for a single-instance MVP. Higher concurrency should use Redis Pub/Sub or an event bus.
11. The real-redacted evaluation workflow provides import, validation, and execution only. Authorized source data must be supplied by its owner.
12. Files are stored locally. Production should use MinIO/S3 with malware scanning, encryption, and retention policies.
13. Audit records are readable and protected from business-UI mutation, but WORM storage or cryptographic tamper evidence is not included.
14. The current scope excludes Word add-ins, e-signatures, automated legal conclusions, automatic approval, automatic source-file overwrite, complex multi-tenancy, Kubernetes, and pgvector.
15. Production does not seed demo users, sample contracts, or default approval templates. First deployment must create an administrator, business users, and approval templates through a controlled provisioning process. Submitting a contract without a matching approval template returns an explicit error.

## Repository Layout

```text
backend/
  app/
    api/ application/ auth/ parsers/ retrieval/ rules/ services/ tasks/ tools/ workflow/
  evaluation/
    real-redacted/
  migrations/
  scripts/
  tests/
frontend/
  scripts/smoke-ui.mjs
  src/components/
  src/lib/
docker-compose.yml
deploy/
README.md
README.en.md
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for environment setup, test commands, pull-request checks, and security/data requirements.

## License

Released under the [MIT License](LICENSE).
