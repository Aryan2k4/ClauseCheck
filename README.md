# ClauseCheck

**[Open the live demo](https://clausecheck-aryan.onrender.com/)** · [Source for the demo](public_demo/) · [Evaluation results](EVALUATION.md)

A university policy desk for students and staff. A student can ask a question in ordinary English, inspect a page-level citation, clarify an ambiguous term or refer a gap to a policy manager. The manager checks a draft before replacing any searchable rule. A campus administrator controls access and reviews the audit trail.

### Try it without an account

Ask “How long can I keep a library book and a camera?” and open the two citations. Then try “How long can I keep a library book? What is the late fee?” to see how the service handles missing evidence. The free service may take a minute to start after inactivity.

1. Select **Ask about library book** under the first answer, then ask “Can I renew it?” Repeat with the camera. Only the selected subject carries over. A new search checks whether a renewal rule exists.
2. Open a citation and expand **Revision history**. The demo highlights words added or removed since an earlier revision. Only the current version enters retrieval.
3. Expand **Inspect the evidence** to compare the retrieved passages and see which one was cited. A similarity score describes a match, not the probability that the answer is correct.
4. Choose **Save answer and citations** to download a text record with the question, result, snapshot ID and source passages. The browser produces this file locally. Leave personal information out of demo questions.

The public FastAPI app runs the same question planner, TF-IDF and MiniLM retrieval, cross-encoder reranking, RoBERTa evidence checks and numerical comparisons on a read-only set of fictional guides. It quotes the evidence and skips FLAN generation. It has no connection to private databases, account routes or uploads. Recent ranking results can remain in a bounded memory cache. Use example questions without personal details.

The public demo uses one process. It keeps up to 256 temporary topic references. They expire after ten minutes, a restart, or a snapshot change. If a reference expires, ask the full question again. A user can still select the wrong topic, so the interface displays the rewritten search. For a local browser check, run `python -m tests.demo_browser` after installing the development dependencies, models and Chromium.

To reproduce this public edition locally, run `docker build -f public_demo/Dockerfile -t clausecheck-demo .` and `docker run --rm -p 127.0.0.1:10000:10000 clausecheck-demo`. Open [the demo on this computer](http://127.0.0.1:10000/). Render runs this Dockerfile from the repository root with the readiness check at `/health`. Deploy new commits manually after verification.

**Start here** · [First lesson and 30 viva answers](docs/LEARNING.md) · [Architecture](docs/ARCHITECTURE.md) · [Threat model](docs/THREAT_MODEL.md) · [Evaluation](EVALUATION.md) · [Verification](docs/VERIFICATION.md)

## First run from a clean checkout

Use Python 3.13 or 3.14, Docker with Linux containers and Compose v2.24.4 or later. Allow several GB of **free** disk space for layers and build cache. Keep additional headroom for the WSL virtual disk and Windows paging. Internet access is required to obtain dependencies, containers and approximately 273 MB of pinned models. Inference runs locally.

From the repository root, run

```sh
python configure.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

### Local sign-in

With Docker Desktop running, double-click [start.cmd](start.cmd) on Windows. On another platform, after the commands above, use the following local-only setup.

```sh
python -c "from pathlib import Path; Path('runtime').mkdir(exist_ok=True)"
docker compose cp app:/data/local.crt runtime/viewer.crt
docker compose -f compose.yaml -f deploy/desktop.yaml up -d --no-deps --force-recreate --wait viewer
```

Open [ClauseCheck on this computer](http://127.0.0.1:8772/) in Edge or Chrome. This optional viewer publishes only to the host loopback interface. It uses plain HTTP on the local browser hop and verifies the exact local certificate over TLS inside Docker. The direct HTTPS endpoint on port 8771 still uses a self-signed certificate. No Windows trust changes or browser security exceptions are needed. Keep the viewer off public networks. Close it with `docker compose -f compose.yaml -f deploy/desktop.yaml stop`. Relaunch after any certificate change. A multi-user computer, hostile peers in the Compose network and other untrusted services on the same loopback host are outside this development setup's trust boundary.

1. **Student.** Select Register, use a test email you control and a unique password of 12–128 characters. Sign in. Self-registration creates a student in Campus. Email ownership is not verified. Treat all Campus documents as available to any registrant.
2. **Administrator.** Open the local, ignored `.env` privately. Use `CC_ADMIN_EMAIL` and the randomly generated `CC_ADMIN_PASSWORD`. Change it under Account. Bootstrap runs only when no admin exists. Changing the variable later will not reset an existing account. Protect the file and database. Do not share screenshots containing secrets.
3. **Manager.** Register another student in a separate browser profile. In the admin session, open Users and assign Policy manager to this account. Sign in again as the manager. A role or workspace change invalidates existing sessions.
4. **Optional isolation.** Admins can create another workspace and move an account to it. One account belongs to one workspace. New workspaces start empty. Managers and students in one workspace cannot search another. The admin directory and audit log span the installation.
5. **Demo.** Local configuration sets `CC_SEED_DEMO=1`. The initial 24 fictional revisions represent 22 published sections across seven guides. A demo marker appears in Sources. Set the flag to 0 before first start to begin empty. `docker compose exec app python seed_demo.py` explicitly seeds only an empty Campus. A sample upload is in [samples](samples/art-studio.txt).

Keep `.env` for restarts. Use `docker compose stop` and `docker compose up -d --wait`. Volumes retain PostgreSQL and the 90-day local certificate. Retain database credentials when rebuilding. Do not erase volumes to fix a login problem. Windows users may also double-click `start.cmd`. If Docker is unavailable it starts the separate SQLite edition.

### Portable edition for studying

Stop the Docker app first if using the same origin. From PowerShell use

```powershell
python configure.py
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe fetch_models.py
.venv\Scripts\python.exe run_local.py
```

On Linux or macOS substitute `.venv/bin/python`. SQLite stores its own accounts, documents and history in `runtime/campus.db`. English Tesseract must be on PATH to read scans outside Docker. Keep the same edition for subsequent work. To change the local port, change both `CC_PORT` and `CC_ORIGIN` in the local file. The generated local certificate renews on startup when seven days remain. After starting the SQLite server, run python local_portal.py in a second terminal in the project folder to use the local viewer.

### Earlier versions

The former unauthenticated edition kept its own ledger and SQLite file or PostgreSQL volume. The new installation uses a separate Compose project and tables. It never silently publishes legacy text or associates anonymous telemetry with new accounts. Keep old storage offline. For approved policies, export the original files or text and upload them using the new review workflow. The standalone catalogue exercises remain available. A previous publisher token alone cannot grant access.

## Five-minute demo

1. As a student ask “How do I renew it? Where can I book a room for group study?” Choose a renewal topic. Check both citations and Inspect retrieval. Try Exact quotation to see original wording. Press Shift+Enter to add a line. Check the follow-up box to use the previous answer in the current view.
2. Ask “What is the campus bus pass fee?” The sample guides describe how to apply without giving the price. Rate the answer, then select Escalate to a policy manager. Only a submitted message or rating makes the relevant exchange visible to staff.
3. In the manager session check Feedback and Escalations. Send a response. Open Notifications as the student and mark the reply read. Refresh or navigate to see new notifications.
4. In Documents upload a UTF-8 TXT, Markdown or PDF file. Specify one document, section, positive revision and audience per upload. Processing is asynchronous. Inspect its timeline and extracted text. Send the draft for review. Publish it in Review queue. Upload revision 2 and repeat the question before and after publication. A failed extraction remains visible. Correct it with a new revision.
5. In Evaluation compare a saved benchmark with the active snapshot. Then inspect the workspace operational totals and the administrator audit log. Historical answers remain labelled as saved snapshots.

## Architecture

```mermaid
flowchart LR
    UI[Same-origin browser] --> API[HTTPS FastAPI]
    API --> Auth[Cookie session, CSRF, role]
    Auth --> Repo[Scoped SQL repositories]
    Repo --> PG[(PostgreSQL and pgvector)]
    Repo --> Worker[Upload queue and OCR worker]
    Worker --> Review[Draft and review]
    Review --> PG
    PG --> Only[Published and audience filtered]
    Only --> Mix[MiniLM + TF-IDF + reciprocal ranks]
    Mix <--> Cache[(Redis ranking cache)]
    Mix --> Pair[Cross-encoder]
    Pair --> Reader[Evidence checks and span reader]
    Reader --> Answer[Quote, calculate, clarify or abstain]
    Answer --> UI
```

```mermaid
erDiagram
    SPACES ||--o{ ACCOUNTS : contains
    SPACES ||--o{ POLICY_DOCUMENTS : scopes
    SPACES ||--o{ QUESTIONS : partitions
    ACCOUNTS ||--o{ SESSIONS : owns
    ACCOUNTS ||--o{ QUESTIONS : asks
    QUESTIONS ||--o| ESCALATIONS : generates
    ESCALATIONS ||--o{ NOTIFICATIONS : triggers
    ACCOUNTS ||--o{ NOTIFICATIONS : receives
    ACCOUNTS o|--o{ AUDIT_TRAIL : acts
    SPACES ||--o{ STATUS_CHANGES : logs
    POLICY_DOCUMENTS ||..o{ STATUS_CHANGES : lifecycle
    ESCALATIONS ||..o{ STATUS_CHANGES : lifecycle
    POLICY_DOCUMENTS ||..o{ PASSAGE_VECTORS : content_key
```

Dashed lines are logical relationships. Status changes carry a shared entity UUID. Embeddings use a content-derived key. Ratings live on questions. Request buckets have independent expiries. Alembic upgrades at startup under a PostgreSQL advisory lock. The normal database role has schema privileges and no superuser rights. The database init script installs pgvector. The portable version uses NumPy cosine search and no Redis dependency.

## Decisions and limits

- Authentication and the role filter run on the server. Search indexes are built from published, permitted rows only. Each workspace is capped at 1,500 passages. Use an isolated database and a separate security review before increasing the limit.
- Instead of trusting generated filenames, the server stores upload bytes in SQL. PDFs are limited to 30 pages, 3 MB and 80,000 extracted characters. A worker checks text layout and uses OCR for pages without text. Complex tables, mixed image/text pages and poor scans need manual review. The original file is discarded after parsing. Retain your institutional originals separately.
- The planner recognises English grammar and policy terminology. It uses prior context only by explicit request and on the same snapshot. A constrained local FLAN model can suggest an existing subject. New numbers and arbitrary generated commands are never accepted as a plan. It can still choose a wrong referent. There is no general autonomous agent.
- Retrieval uses the same permitted snapshot for up to eight parts within 500 characters. Calculations cover explicit duration, simple count thresholds, time windows, minimum notice and attendance. Subject vocabulary and conservative English rules remain. No lookup table maps test questions to answers. The tool cannot adjudicate eligibility, invent exceptions or guarantee safe handling of every phrasing.
- Manager review is a workflow gate. A single manager can submit and publish. The optional administrator-only bulk compatibility routes require a second publisher credential and apply transitions in one transaction. Disable them by removing `CC_ADMIN_TOKEN`. Normal browser upload always uses the queue.
- Logs contain route templates, opaque IDs, status and timing. Managers see recent workspace metrics. The system has no external alert service, enterprise single sign-on or automatic retention schedule. See [operational risks](docs/THREAT_MODEL.md).

## Configuration and API

| Variable | Purpose |
|---|---|
| CC_ADMIN_EMAIL, CC_ADMIN_PASSWORD | First administrator credentials. Generated locally by configure.py unless set. |
| POSTGRES_PASSWORD, CC_DB_PASSWORD | Separate database initialization and application credentials. Use URL-safe random values. |
| CC_REDIS_PASSWORD, CC_REDIS_URL | Private Redis credentials and optional ranking cache. Compose supplies the URL. |
| CC_ORIGIN, CC_PORT | One exact HTTPS origin and host port. No cross-origin clients. |
| CC_DATABASE_URL | Optional SQLAlchemy URL for the portable app. Compose injects the pgvector database URL. |
| CC_SESSION_SECONDS | Absolute session lifetime, default eight hours. |
| CC_LOGIN_LIMIT, CC_QUERIES_PER_MINUTE | Default 8 attempts per account in 5 minutes, 24 per network address, and 30 questions per user per minute. |
| CC_DATA, CC_MODELS, CC_THREADS | Data folder, model directory and ONNX threads. |
| CC_SEED_DEMO | 1 to seed an empty public workspace. |
| CC_TLS_CERT, CC_TLS_KEY | Supply a trusted pair outside a local demonstration. |

Use the browser's Network tab to trace requests. An authenticated administrator can open [the OpenAPI schema](http://127.0.0.1:8772/openapi.json). Start with `GET /api/session`. A client retains both cookies and sends `X-CSRF-Token` from the response on every POST, including login. Replace the nonce after login. List routes use offset and limit. The normalized error body includes detail, status and request ID. HTTP 200 with unsupported means a valid request without sufficient evidence.

## Reproduction and CI

In a fresh virtual environment with its interpreter selected, run

```sh
python -m pip install -r requirements-dev.txt
python fetch_models.py
ruff check .
ruff format --check .
python -m mypy clausecheck
python -m pytest -q
python -m playwright install chromium
python -m tests.browser
python -m pip_audit --local
python -m tools.scan
python evaluate.py --split independent --output runtime/independent.json
```

A local Edge installation can be selected with `CC_BROWSER=msedge`. Browser tests create disposable accounts. Only use the external test URL option against a dedicated test project. CI builds a fresh stack and reruns browser tests on PostgreSQL. See [verification](docs/VERIFICATION.md) for exactly what ran here.

The four current evaluation sets contain 79 authored questions. The evaluator checks the target section and expected phrases or a correct abstention, validates every citation and records top-three retrieval, reciprocal rank and measured latency. [Results and limitations](EVALUATION.md) include the original 16/18 challenge. These tests use fictional documents. A credible external estimate needs fresh labels from independent reviewers.

## Hosting

[Hosted Compose override](deploy/hosted.yaml) is for an authorised Linux host with DNS, firewall, backups, encrypted storage and a certificate. Set `CC_ORIGIN` to your HTTPS domain and `CC_TLS_DIRECTORY` to an absolute directory containing fullchain.pem and privkey.pem readable by UID 10001. Run `docker compose -f compose.yaml -f deploy/hosted.yaml config --quiet` then the same command with `up -d --build --wait` replacing `config --quiet`. It publishes port 443, disables the sample seed and batch credential and mounts the certificate directory read-only. Start with a **fresh** project and database. Turning off seeding does not erase earlier examples. Evaluate institutional access requirements before exposing self-registration. No public instance is provisioned by these files.

The hosted override deliberately excludes the desktop viewer. Use a DNS name and matching full certificate chain from a trusted issuer. At startup a local TLS handshake verifies server name, validity, chain and private key before the app serves public traffic. A localhost origin or incomplete pair stops startup. The live health check repeats certificate validation. Renew through the certificate provider and recreate the app container to reload updated files. Monitor expiry separately. Do not copy the local .env, database or private keys to your public repository.
