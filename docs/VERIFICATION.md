# ClauseCheck delivery and verification

This is a local university capstone. The normal installation runs one HTTPS FastAPI application, PostgreSQL with pgvector and a private Redis cache. The portable development path uses SQLite and NumPy. The [README](../README.md) covers setup, the [architecture plan](ARCHITECTURE.md) records the original state, the [threat model](THREAT_MODEL.md) describes trust boundaries and the [learning guide](LEARNING.md) explains how to defend the design.

## What was delivered

- Account registration as a student, expiring database sessions, password change and admin-assisted reset. Admins grant roles and workspace access. Private history, actor checks, CSRF, upload validation, login and query limits, audit records and structured request logs are enforced on the server.
- Manager upload, extraction, failure history, review, publication and archival. Only published, audience-permitted passages reach retrieval. A new draft cannot displace a released rule. Students can rate answers and escalate unresolved questions. A staff reply creates an in-app notification.
- Hybrid retrieval with explicit evidence checks, revision and page citations, local inference, scoped follow-ups, multi-part answers, ambiguity choices and conservative numerical comparisons. A saved benchmark and a live query are distinct.
- A role-aware browser interface with lists, search, dark and light themes, a source viewer, retrieval inspection and feedback. The application uses real data. The initial corpus is clearly marked fictional.
- A versioned database baseline, Compose deployment files and a GitHub Actions workflow. Python source, local model manifests, evaluation fixtures, saved reports, tests and teaching materials are included. Passwords, database files and downloaded model weights are excluded from the source archive.

## Observed results

| Check | Result |
|---|---|
| Clean local Git checkout | Generated its own secrets, checked model digests and started a dedicated Compose project with fresh volumes, migrations, sample data, local TLS, Redis and PostgreSQL. The Docker build reused cached base and dependency layers. |
| Main local deployment | The final image passed the Compose health checks. Verified HTTPS with the local certificate, the five browser assets against the source files, anonymous denial of the user directory, administrator sign-in, OpenAPI access, 22 published demo sections from 24 stored revisions and denial after logout. The hosted probe also worked against this local endpoint with an explicit test trust file. |
| Python suite | 128 tests and 53 subtests passed. One Starlette warning concerns the TestClient transport and the future switch from httpx to httpx2. |
| Permission and lifecycle tests | Guest rejection, student-only registration, role checks, expiry, reset reuse, wrong origin or token, owner and workspace isolation, hidden drafts, staff-only rules, publication conflicts, failed extraction and stale conversation context passed. |
| PostgreSQL integration | In a disposable schema the suite verified rollback of a conflicting publication, safe duplicate submission, restart, retrieval of revision 3 and query accounting. |
| Browser workflows | Playwright with Edge completed the same student, manager and administrator exercise on local SQLite and the clean Compose deployment. Tested mobile and desktop widths, dark mode, Escape to dismiss a source, registration, login, logout, access changes, asking, rating, escalation and notification, publishing, feedback, audit and saved evaluation. |
| Mixed questions | The browser selected scholarship renewal after an ambiguous request and verified the room-booking answer remained visible. Automated tests also covered the assignment-grade and attendance scenario, exact boundaries, unsupported parts and references to prior answers. |
| OCR and publication | An additional local HTTPS check uploaded a synthetic one-page image-only PDF on the disposable stack. The worker extracted the 12-day hammer return rule. The draft was hidden from Sources. After review and publication, two fresh requests cited Hammer loans, revision 1, page 1. Redis held eight keys at the end of the exercise. |
| Evaluation | 15/15 development, 30/30 former holdout, 18/18 challenge, 16/16 additional. Across 79 authored examples, 52 supported cases passed and 27 were correctly declined. All 52 citations matched their indexed metadata and text. [Method and original misses](../EVALUATION.md). |
| Quality checks | Ruff lint and formatting, mypy for the 26 application modules, JavaScript syntax, Python package consistency, pip-audit and the project secret scan passed locally. The audit reported no known vulnerabilities for that Python environment at the time of the check. |
| Teaching materials | Executed each of five Python examples and checked the output. The guide includes seven lessons, a file map, 30 viva questions with answers, a practice pitch and time-boxed exercises. |

### Reproduce the checks

Start with the development environment and model fetch commands in the [README](../README.md). The following commands use the Python interpreter selected in the virtual environment.

```sh
ruff check .
ruff format --check .
python -m mypy clausecheck
node --check web/app.js
python -m pip check
python -m tools.scan
python -m pip_audit --local --progress-spinner off
python -m pytest -q
python -m playwright install chromium
python -m tests.browser
python evaluate.py --split dev --output runtime/recheck-dev.json
python evaluate.py --split holdout --output runtime/recheck-holdout.json
python evaluate.py --split challenge --output runtime/recheck-challenge.json
python evaluate.py --split independent --output runtime/recheck-independent.json
```

Run the following **in a fresh disposable checkout** with a separate project name, an unused local HTTPS port and unused database port 54928. These example commands use PowerShell. They create users and policies in the test database. Never point the helper at a live campus. The application container uses the restricted database account. The separate test harness uses a disposable privileged connection to create and remove only its own random test schema.

```powershell
$env:CC_PORT = "18774"
$env:CC_ORIGIN = "https://localhost:18774"
python configure.py
docker compose -p cc-check -f compose.yaml -f deploy/ci.yaml up -d --build --wait --wait-timeout 240
python -m tools.compose_checks
docker compose -p cc-check -f compose.yaml -f deploy/ci.yaml stop
```

Use a fresh project name and fresh local configuration for another clean run. Close that test shell before starting the normal installation so its environment overrides do not carry across. The OCR check was a separate end-to-end experiment. Reproduce it in the disposable workspace with a legible English image-only PDF. First confirm the timeline and that a student cannot read the draft, then publish, ask a question and check the original page.

## Desktop and hosted certificate update

The local browser visited the sign-in page without accepting a security warning. An Edge test using normal certificate settings completed sign-in, verified both secure cookies, opened Sources and signed out. Unexpected Host, cross-site and foreign Origin requests were rejected. The site was rebuilt and the checks repeated. The six added TLS and viewer tests bring the total to 128. The container accepted a matching certificate with an explicitly trusted test file and rejected the unrelated host and an untrusted issuer. The hosted configuration lists only the database, Redis and app services. A live public domain still needs DNS, a matching trusted certificate and a separate public smoke test.

## What broke during verification

- An earlier 16/18 challenge run declined two supported queries. The original report and test cases remain available. Subject resolution and a separately checked reader recovered both in this run.
- Browser verification exposed missing clarification options in the API response model. Restoring the field allowed follow-up choices to reach the interface. The test selects one and checks that an unrelated part survives.
- An interrupted local Docker build left cached layers with zero-length files. A subsequent build reused them and the application exited immediately. The final Dockerfile copies only runtime inputs and checks the application entry point, browser assets, migrations and model loading during the build. The working stack was rebuilt after storage was made available.
- Initial package auditing identified vulnerable versions. Dependencies were updated and the scan was rerun. A passing audit does not cover every native library or future disclosure.

## Limits of this report

This is local verification on Windows with Docker Desktop running Linux containers and a Chromium-family browser. The GitHub workflow has not been run on a hosted runner. The hosted Compose override was configuration-checked. The probe ran locally, without an external domain or public TLS chain. There was no public deployment, external penetration test, full accessibility certification, high-concurrency load test or independent evaluation on real university documents.

Interpret each result narrowly. The English planner uses domain vocabulary and explicit numerical guards. It can miss intent, confuse references or fail on incomplete, contradictory or scanned policies. Matching citations establish provenance. Checking whether a conclusion is complete requires further review. The fictional case sets are regression checks. New institutions need separate evaluations, controlled enrolment, stronger operational monitoring, backups and a defined data-retention policy. See [remaining risks](THREAT_MODEL.md).
