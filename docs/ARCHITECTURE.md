# ClauseCheck architecture and implementation plan

## Before implementation

The starting folder is an exported codebase without Git history. I inventoried the source, tests, course exercises, UI, assets, reports, model manifest, fixtures and launchers. Local credentials and runtime data are private and excluded from the review and distribution.

* clausecheck/api.py exposes a public single catalogue, a per-process IP throttle and a shared bearer secret for immediate publication. This does not establish student identity or protect an individual answer.
* storage.py has SQLAlchemy Core tables for revision triples, embedding bytes, sequence and query telemetry. It seeds the fictional corpus on database creation. The latest revision wins immediately. There is no draft, audience, tenant, account or review boundary.
* documents.py reads TXT, Markdown and text PDFs into page-aware 100-word chunks with 20-word overlap. models.py verifies four local ONNX snapshots. search.py fuses lexical and dense ranks, reranks, checks evidence and optionally shortens quoted text with FLAN. planning.py, evidence.py, answers.py and attendance.py implement English heuristics, clarification, arithmetic and refusal. Some assumptions about one policy's phrasing are too narrow.
* web/app.js keeps history in the tab. Old views expose the catalogue and benchmark without login. Original tests cover retrieval, ambiguous questions, immutable revisions, telemetry, ingestion and PostgreSQL rollback. Generated reports use an isolated seed, not an independent production sample. catalog.py and Lesson 1 are useful standalone learning exercises.
* Docker uses a non-root app and PostgreSQL. The portable runner uses SQLite. Missing controls include TLS for secure cookies, migrations, CSRF, access checks, durable processing, audit, isolation, operational metrics, dependency and secret checks, and role-based browser tests.

## Target architecture

```mermaid
flowchart LR
  Browser -->|same-origin HTTPS|API[FastAPI routes]
  API --> Guard[Session, CSRF, role, workspace]
  Guard --> Services[Questions, workflow, administration]
  Services --> Repo[SQLAlchemy repositories]
  Repo --> DB[(PostgreSQL + pgvector)]
  Worker[Background ingestion] --> DB
  Worker --> Parser[Bounded extraction and OCR]
  Services --> Scope[Published audience filter]
  Scope --> Index[Immutable permitted snapshot]
  Index --> ML[TF-IDF + MiniLM + cross-encoder + QA]
  ML --> Proof[Evidence checks, calculations, citations]
  Index --> Cache[Optional Redis]
```

1. Give each account a single workspace. Registration creates a student in the public campus. An administrator can create private workspaces, move accounts or grant roles. Every data access must scope first. Only the relevant user's own questions can enter conversation context, feedback and escalation. Staff see explicitly submitted cases and rated answers in their workspace. Administration of identities and audit is global.
2. Replace shared-secret web access with Argon2id, random server-side sessions, secure host-only cookies, same-origin checks and CSRF tokens. Password, role or workspace changes revoke sessions. First administrator comes from the environment. Audit actions without recording passwords, reset codes or session tokens.
3. Introduce an Alembic baseline alongside existing tables. Preserve legacy data and the offline evaluation repository. Use a separate managed catalogue with explicit seed/import. Scope a published snapshot before indexing, key caches by content and permissions and invalidate on change. PostgreSQL holds vectors for exact similarity. SQLite retains a local fallback. Treat all text as untrusted. Model-generated content can never confer access or create citations.
4. Persist upload jobs in SQL. Claim work with an atomic status change, parse outside the request, store failure or draft, require review, serialize publication and archive the earlier revision atomically. Preserve the original admin import contract for intentional privileged publishing with additional authentication and an audited workflow. An escalation has an owner, timeline, response and notification.
5. Use plain HTML, accessible controls, dark and light themes, and role-aware screens. Keep the previous quotation mode, retrieval inspector, examples, evidence links, evaluation, votes and history. Pagination and bounded payloads constrain cost.
6. Keep the existing tests and assertions. Adapt transport fixtures to use real HTTPS sessions. Add negative permission, lifecycle, session, clean migration and browser coverage. Record independent and regression results separately. CI checks Python, web, tests, dependencies and secrets.

## Delivery boundaries

A small-campus deployment is the target. Limits on model quality, OCR, privacy, operations, and observed test coverage must be explicit. A public deployment requires an authorised hosting target and managed TLS. Provide deployable configuration without sending student data to an external service. See the final README, threat model and verification report for tested configurations.
