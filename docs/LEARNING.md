# Learn ClauseCheck from the first Python dictionary to a project viva

Use the [startup instructions](../README.md) once. The local site opens on the computer running it. You can also read this guide offline on a tablet. All policy facts here belong to the fictional Campus demonstration. Do not apply the percentages or deadlines to a real university.

## What problem are you solving?

A student reads two notices about a book loan. One says 14 days, another says 21. Which one applies? If a manager is working on a third notice, should a student see it? What if the student also asks for the fine and the guide never mentions one?

ClauseCheck gives the student the current passage, shows the document and page, and separates what is supported from what needs staff help. A policy manager checks new revisions and handles unanswered questions. An administrator manages identities and can inspect actions. The university remains responsible for decisions.

**First experiment.** Register as a student. Ask “How long can I keep a library book?” Open the citation and find Library Guide, Borrowing, revision 2, page 1. Now ask “How much does a campus bus pass cost?” A passage listing the application office does not give a price. You should be able to explain why the first request gets evidence and the second can be escalated.

## How to use three hours today

| Minutes | What to do | Explain it aloud without notes |
|---|---|---|
| 0–15 | Try the two questions. Read the citations. | Why can a sensible answer be a refusal? |
| 15–60 | Do Lessons 1–2. Type the Python examples. | Which row is visible, and what does a decorator do? |
| 60–90 | Follow one request in the browser in Lesson 3. | How does the server identify me and protect another student? |
| 90–100 | Take a break. | |
| 100–135 | Draw retrieval and work the number example in Lessons 4–5. | How can the top result be wrong? |
| 135–160 | Trace publication, feedback and escalation in Lesson 6. | What if the file is corrupt or an older revision arrives late? |
| 160–180 | Practise the pitch and five viva questions. | Explain one design choice, one test and one limit. |

For a second session, run Lesson 7, inspect the module map, rerun the tests and do the remaining questions. A useful standard for understanding is being able to predict a change, run it safely, then explain any difference.

## Lesson 1 · A policy is data

Open [policies.py](../policies.py). Each slip is a dictionary. A **key** names one field. A **value** holds its contents. Type this into a scratch file in the repository root and run it with Python.

```python
from policies import RULES

record = RULES[0]
print(record["text"])
print(type(record["version"]).__name__)
print([r["version"] for r in RULES if r["section"] == "Borrowing"])
```

You should see the 21-day sentence, `int` and `[2, 1, 1]`. Why three numbers? The Equipment Guide also contains a Borrowing section. A section name alone is an unsafe identifier.

- `RULES` is an ordered list. `[0]` selects its first member. First in the file can differ from newest revision.
- `record` and `RULES[0]` refer to the same dictionary. Editing one would affect the other. `dict(record)` makes a shallow copy. Nested objects would still be shared.
- The comprehension reads as “collect each version for records whose section equals Borrowing.” `==` compares values. `=` binds a name.
- A tuple such as `("Library Guide", "Borrowing")` can be used as a dictionary key because both strings are hashable and the tuple is immutable. A list can change and cannot be a key. A tuple containing a list also cannot be hashed.
- A set such as `{r["source"] for r in RULES}` removes duplicate names. It loses the relationship between section and version.

**Now write a function.** This small exercise imitates a single workspace with one audience and preselected policy rows. The real database also checks workspace, role, publication and the active marker.

```python
from policies import RULES


def released(rows: list[dict]) -> dict:
    current = {}
    for row in rows:
        if row["status"] != "published":
            continue
        key = (row["source"], row["section"])
        if key not in current or row["version"] > current[key]["version"]:
            current[key] = row
    return current


demo = [dict(r, status="published") for r in RULES]
demo.append(dict(RULES[0], version=3, text="Proposed change", status="draft"))
active = released(demo)
print(active[("Library Guide", "Borrowing")]["text"])
assert len(active) == 3
assert active[("Library Guide", "Borrowing")]["version"] == 2
```

`def` creates a function. Type hints help your editor and type checker. Python does not enforce these hints on its own. `continue` skips the rest of the loop for a draft. `or` short-circuits, so the first record for a key never requires looking up a missing key. `return` sends a dictionary to the caller. `print` displays a value and returns `None`. Replacing `return current` with `print(current)` would make `active` equal to `None` and break the lookup.

Each slip is visited once. With ordinary dictionary lookup the expected work is O(n), and extra memory is O(k) for k distinct keys. This example permits multiple released rows so you can practise grouping. The live app archives the old one when publishing. **Pehle permission aur status check karo, phir search karo.** A bigger revision number alone proves nothing.

**Try it yourself.** Change only the scratch draft to published and predict which line fails. Then add a second section with the same name in a different guide. It should get a distinct key. [Lesson 01](../LESSON_01.md) and [my_turn.py](../my_turn.py) are additional Python practice with the original slips.

## Lesson 2 · Functions, decorators and objects

A function is a value in Python. You can pass it to another function, return one, or save it on an object. A decorator takes a function and provides a callable in its place. It can also register the original function and return it unchanged. This is the connection between the Python interview question and an actual FastAPI route.

```python
from functools import wraps


def count_calls(fn):
    count = 0

    @wraps(fn)
    def wrapper(*args, **kwargs):
        nonlocal count
        count += 1
        print("call", count)
        return fn(*args, **kwargs)

    return wrapper


@count_calls
def label(guide: str, revision: int) -> str:
    return f"{guide} / revision {revision}"


print(label("Library Guide", revision=2))
print(label.__name__)
```

The output is `call 1`, `Library Guide / revision 2` and `label`. `@count_calls` is equivalent to assigning `label = count_calls(label)` once when the function is defined. The wrapper remembers `fn` and `count` in a closure. `nonlocal` lets it update the surrounding variable. `*args` collects positional values and `**kwargs` collects named values. `wraps` retains information such as the name and exposes the wrapped function for inspection. Forgetting the inner `return` loses the result. This counter is a teaching example. A multi-process rate limiter needs shared storage.

In [routes/questions.py](../clausecheck/routes/questions.py), `@router.post("/ask", response_model=Answer)` registers a function for POST requests. The router prefix adds `/api`. FastAPI reads the signature and runs `Depends(actor)` to resolve the authenticated account. Registration and authentication perform separate jobs.

```python
class Shelf:
    def __init__(self, rows):
        self.rows = list(rows)

    def titles(self):
        return sorted({row["source"] for row in self.rows})


from policies import RULES

shelf = Shelf(RULES)
print(shelf.titles())
```

This prints the two guide names in alphabetical order. A class describes behaviour. An instance holds its own state. `__init__` sets the initial attributes. `self` is the particular instance receiving a method call. `shelf.titles()` is equivalent here to `Shelf.titles(shelf)`. In the actual project, `Catalogue` keeps a database connection manager and models. `Index` keeps one set of passages, the search matrix and a planner. The separation lets one running application serve different authorised collections.

## Lesson 3 · Follow one request from the browser to SQL

A browser is the **client**. The **server** is the Python program listening for requests. An **endpoint** is a method and a path such as `POST /api/ask`. JSON is a text format for structured values. A database is where information survives closing the browser.

```text
Student → browser → HTTPS → origin and CSRF checks → FastAPI route
                                    ↓
                           session → account → role
                                    ↓
              permitted documents → snapshot → search → evidence
                                    ↓
                 saved answer and owner → JSON → visible citation
```

1. Open your browser's Network panel in a local test session. Clear the list. Ask a question. Select `/api/ask` and look at the request body. Do not copy cookie or token values into your notes.
2. The request may contain `{"question":"How long can I keep a library book?","mode":"quote"}`. The backend validates shapes and lengths. It gets the identity from a server session. A role supplied in the question cannot grant privileges.
3. At sign-in, a password is checked using Argon2id, a deliberately expensive one-way password verifier. A session is a random identifier that the browser keeps in a cookie. SQL stores its digest and expiry. Secure restricts transport to HTTPS. HttpOnly blocks ordinary JavaScript from reading the cookie. SameSite Strict limits cross-site sending.
4. Cross-site request forgery (CSRF) exploits a browser sending cookies automatically. The app checks the exact origin and requires an explicit header token for changes, even login. The bootstrap `GET /api/session` supplies the token to this page. Login rotates it. A token and a session are different things.
5. The server throttles each account and acquires a processing slot. If context is requested, a SQL lookup includes the owner and workspace. The evidence source is checked again against the current catalogue. A request cannot borrow another student's saved answer.
6. View `status`, `reason`, `citations`, `parts` and `snapshot` in the response. The validated result and the user ID are saved together. A `finally` block gives back the processing slot even if an exception occurs. The browser constructs text nodes, so policy text stays text.
7. Open History. You are reading a saved result. Ask again after a publication to get the current result. History can legitimately show an older revision.

**Read this simplified SQL.** The colon names are bound parameters. The actual repository builds expressions in SQLAlchemy.

```sql
SELECT source, section, version, text
FROM policy_documents
WHERE workspace = :workspace
  AND status = 'published'
  AND active = 1
  AND audience = 'campus'
ORDER BY source, section;
```

The server obtains the workspace from the session. The last condition applies to a student. A manager can also see staff policies inside that workspace. Parameter binding keeps values separate from SQL syntax. It cannot decide who owns the row. That still requires an ownership predicate.

**Debug by layer.** HTTP 401 suggests a missing or expired login. A 403 suggests the origin, CSRF or role check failed. A 404 may hide a record belonging to another person. A 409 flags a conflict such as a stale workflow action. A 422 points to invalid input. A 429 asks you to slow down. A 503 can mean the engine is busy. An HTTP 200 with `unsupported` is a successful request with inadequate evidence. Check the request ID before debugging the model.

## Lesson 4 · How search works

Retrieval means finding relevant passages. In retrieval-augmented generation (RAG), the retrieved text gives the model context when a question arrives. This system uses hybrid retrieval followed by reranking, extractive question answering, numerical checks and optional constrained local generation. In quotation mode the answer can come straight from a passage. It does not train a model each time the library changes.

**Step A. Build a snapshot.** SQL selects permitted, published sections. Text is split into passages of up to 100 words with 20 words of overlap on long pages. If one contains words 1–100, the next starts at word 81. Overlap can preserve a condition near a boundary. It also increases work and does not join a missing exception from another page. Each passage knows its source, revision, section, page and chunk. A content digest identifies changes.

**Step B. Search in two ways.**

- TF-IDF represents a passage using its words and adjacent word pairs. “Portal” appears in many policies. A rarer phrase like “admit card” can be more useful. TF means term frequency, IDF downweights terms common across documents. The app scales repeated counts logarithmically. Exact vocabulary is valuable for names and acronyms.
- MiniLM converts each passage into 384 numbers called an embedding. Similar meanings can be close even when one says “reserve” and the other says “book”. For example, let a toy question be the unit vector (1, 0) and two toy passages be (0.8, 0.6) and (0, 1). Their dot products with the question are 0.8 and 0. For unit vectors this equals cosine similarity. The real implementation uses PostgreSQL with pgvector or NumPy on SQLite.

**Step C. Combine ranks.** Different methods output different kinds of scores. Reciprocal rank fusion adds a small contribution per position. Counting positions starts at 1. A passage ranked second for words and first for meaning receives `1/32 + 1/31 ≈ 0.06351`. A passage first in just one list receives `1/31 ≈ 0.03226`. Here 30 smooths the difference between nearby positions. Each list contributes up to 20 hits. Zero-overlap word hits are skipped.

**Step D. Read the pairs.** The search keeps the ten best fused candidates and includes the top three semantic hits even when fusion missed them. A cross-encoder reads a question and passage together. It can match relationships that separate embeddings miss. Scoring every pair this way would cost more. A raw model score such as 2.4 is a ranking signal, never a 240% probability.

**Step E. Check answerability.** The top bus-pass section may describe applying. If the user asked about price, the requested attribute is still missing. The normal relevance gates use a rerank score of at least zero and semantic similarity of at least 0.26 plus compatibility checks. A second reader can review some uncertain matches. It needs lexical support, similarity at least 0.40 and a valid text span beating the no-answer score by at least 1.0. These are project heuristics. Changing a model requires measuring them again.

**Step F. Show proof.** Extractive QA selects words already in the passage. The local FLAN model can suggest a short span or a subject for a follow-up. Code verifies the proposal. An invention must not become a new policy. A complete quotation often preserves an exception better than a short span. Open Inspect retrieval and compare a candidate with the actual citation. The former is a possibility. The latter is the passage used to support the answer.

**Practice.** Ask where classmates can reserve a study space. Then ask its capacity. The guide gives a channel and time limit. A two-hour booking limit cannot tell you how many people fit. If the system returns a capacity, save the exact phrasing and turn it into a regression test.

## Lesson 5 · Mixed questions, numbers and uncertainty

Take your original case. “I have good grades in my assignment but my attendance is almost 75 but not 75, what will happen?”

| Fact or uncertainty | Safe treatment |
|---|---|
| Good assignment grades | Keep grades separate from attendance. The demo rule gives no grade-based waiver. |
| Almost 75 but below it | This gives a direction. It does not give an exact 74% or a rounding policy. |
| What will happen? | Clarify whether the student means placements, exam admission or grades. |
| Placement registration | The demo Placement Handbook, Attendance eligibility, revision 3, requires at least 75% at registration. Below that misses this condition. |
| Exam admission or grade consequences | The placement passage does not establish either. Do not announce a penalty. |

**Hinglish checkpoint.** “Almost 75” ko exact 74 mat banao. Aur placement ka rule exam par automatically apply mat karo.

For “How do I renew it? Where can I book a room for group study?” the first part has several plausible subjects. The second has a usable rule. The planner can split the request, ask a clarifying question for the renewal and keep the room answer. Select Scholarship renewal. Inspect the two sources. The deadline comes from Student Services and the booking channel from the Library Guide. All parts in a single run share a snapshot. A new clarification request searches again.

An optional follow-up uses a single prior answer you selected. The context must be yours, still match the snapshot and have a unique supported subject. The system can replace “it” with a subject and run retrieval again. It does not carry a previous deadline over as evidence. Unrelated questions should stand on their own.

**Do the mathematics yourself.** Compare one exact count against one condition. This is executable in the prepared environment.

```python
from clausecheck.thresholds import comparison

question = "I have 10 credits. Can I apply?"
for rule in (
    "Orientation requires at least 10 credits.",
    "Orientation requires more than 10 credits.",
    "Orientation requires at least 10 credits unless waived.",
):
    print(comparison(question, rule) or "Needs review")
```

The first meets the condition because 10 ≥ 10. The second fails because 10 > 10 is false. The third prints `Needs review` because the exception needs interpretation. The helper reads the operator, number and unit from the passage. It uses Decimal for exact decimal input and declines mismatched units or multiple uncertain quantities. Other helpers handle time, notice and attendance separately. “Meets this condition” leaves other eligibility checks open.

The planner supports bounded English patterns. A long sentence can have one intent, and a short sentence can have three. Splitting on every “and” would break “bring an ID and a printed admit card.” A dedicated attendance module and English vocabulary are deliberate domain assumptions. There is no general reasoning guarantee. Change the policy text in a disposable test and see whether the verdict changes.

## Lesson 6 · Publishing is a controlled change

A policy manager uploads one section at a time. A new file must carry a source, section, positive revision and audience. The filename has no authority to choose a storage path. TXT and Markdown must be valid UTF-8 text. A PDF must pass header and end checks. A valid-looking file can still fail during parsing.

```text
uploaded → processing → draft → review → published → archived
                 ↓          ↑      │
               failed       └──────┘ return to draft for correction
                 ↓
              archived
```

- `202 Accepted` means the job was stored. A background worker claims one job. The claim and status history are durable. A stopped process can leave a job in processing. After 180 seconds it can be reclaimed. The completion update checks the same claim time so a stale worker cannot silently replace a newer result.
- A subprocess parses the bytes. For PDFs it attempts layout text, then plain text and finally English OCR for an empty page. OCR converts pixels to text and can confuse digits. A staff member should check every condition before release. The parser discards the submitted bytes after processing. Keep originals elsewhere.
- The review action works on immutable revision content. A manager can send it back to draft, archive a problem or upload corrected content under a new version. One manager can both submit and publish. A formal university might require a second reviewer.
- Publishing locks the workspace row and checks the latest released version. For the same document and section, the transaction archives the old row, activates the new one and records both transitions. If a check fails, the database rolls back the transaction. A new draft or a failed upload never replaces the published revision.
- The next permitted snapshot reflects the new text. Each in-memory catalogue holds up to eight indexes. With Redis, ranks are cached for five minutes using keys derived from workspace, role, query, model and snapshot. A new snapshot selects a different key immediately. Cache failure falls back to ranking. Redis is optional for ranking and is not the primary record.

**Run the revision experiment in a demo workspace.** Use [the sample upload](../samples/art-studio.txt). Choose a new source and section, process revision 1, review the text and publish it. Change one number in a copy. Upload revision 2 and leave it in draft. In a student session, inspect Sources before review, after review and after publication. Predict each result first. Record old and new citations, then view history. Repeat with a staff-only document to test visibility.

### When evidence runs out

A rating attaches to a saved answer. A manager sees rated exchanges in the same workspace. A student can escalate a question with unresolved parts. One ticket links back to that question. A response resolves the ticket and creates a notification in the same SQL transaction. The student can mark it read. A manager who needs a new policy can publish one through Documents, then reply to the student with the updated section. Uploading alone does not decide a case or automatically close the ticket.

Imagine two managers replying simultaneously. The transaction locks the row on PostgreSQL and checks whether it is still open before changing it. The second response encounters a conflict. This is **concurrency control**. Disabling a button in the first manager's browser cannot protect a second browser.

## Lesson 7 · Prove claims and debug a failure

In the prepared Python environment, use these commands from the repository root. Only run the Compose integration helper on the disposable setup described in the verification report.

```sh
python -m pytest -q tests/test_limits.py
python -m pytest -q tests/test_attendance.py
python -m pytest -q tests/test_campus.py
python evaluate.py --split challenge --output runtime/my-challenge.json
```

1. A unit test checks a small helper like a strict comparison. An integration test makes several parts work together, such as HTTP, SQL and a session. A permission test proves that another account cannot read or change your record. An end-to-end test drives a real browser through the screens.
2. Compare [the historical failures](../reports/challenge-before.json) with [the rerun](../reports/challenge.json). One relevant study-room passage had a weak pair score. A separate reader recovered the evidence. Another question referred indirectly to a lost password. Subject resolution improved retrieval. Adding an exact response for a benchmark question would conceal both underlying problems.
3. A rank measures where a section appears. Top-three recall counts the fraction of supported questions whose right section appears in the first three. Mean reciprocal rank averages 1 divided by the correct rank. For ranks 1, 2 and missing the mean is `(1 + 0.5 + 0) / 3 = 0.5`. Check what each evaluator actually counts.
4. A correct section can still yield a wrong answer. The evaluator also checks required fragments, refusals and citation provenance. Compare 52 supported cases and 27 unsupported cases across the four current sets. All 79 passed this recorded run. These are small authored examples from a known corpus. The additional set was not independently blinded. A p95 time describes the 95th percentile of the measured requests. Slower requests can still occur.
5. When a question fails, write down the exact wording and authorised snapshot. Inspect the planned parts, retrieved candidates, chosen citation and missing attribute. Decide if the issue is extraction, permissions, ranking, evidence or presentation. Add a test before changing the smallest relevant component. Repeat all sets and count false answers separately.

**Design a stronger evaluation.** Ask independent staff to label a new, consented corpus before running inference. Include paraphrases, misspellings, unsupported details, stale revisions, contradictory conditions and role changes. Keep the final holdout hidden from tuning. Measure evidence completeness and wrong-answer rate as well as speed. Benchmark cold startup, warm retrieval and full response latency separately.

## Reading map for every module

Read the Ask path first. Start in `web/app.js`, then follow `routes/questions.py → services/retrieval.py → search.py → evidence.py → answers.py`. Next trace upload and identity. You can inspect search in isolation without giving the offline exercise access to real users. Paths in the first table start inside `clausecheck/`.

| Module | Question it answers | Design decision and trade-off |
|---|---|---|
| `api.py` | Who starts the app? | A factory prepares models, database, worker, routes, headers, request IDs and errors. Tests can create separate apps. Several processes would duplicate model memory. |
| `config.py` | Where do settings come from? | A frozen settings object reads the environment and checks the HTTPS origin. A managed secret store would suit a hosted installation. |
| `contracts.py` | Which values can cross the API? | Pydantic validates Query, Vote, Evidence, Decision, AnswerPart, Answer and Publication. Type annotations alone cannot reject arbitrary JSON. |
| `security.py` | Who may act? | Central password, session, CSRF and role checks make individual routes smaller. Server sessions make revocation straightforward at the cost of a database lookup. |
| `schema_v1.py` | What can SQL store? | SQLAlchemy Core models constraints and foreign keys explicitly. An ORM would give object relationships but add another state layer. Keep this migration baseline stable. |
| `repository.py` | How is data scoped and changed? | Transactions, shared permission predicates, timestamps, pagination, throttles, audit and timeline helpers. Route-specific SQL remains close to the actions that use it. |
| `routes/accounts.py` | How do users get access? | Public registration always creates a student. Login, logout, password changes, reset, role assignment, workspace administration and audit share the account rules. |
| `routes/documents.py` | Who may upload or read? | Staff manage documents and lifecycle. Published sources use the same permission predicate as retrieval. Legacy batch publication is admin-only and requires an extra credential. |
| `routes/questions.py` | Where do questions and replies live? | Handles Ask, saved answers, votes, escalations, replies, inbox, recent metrics and benchmark viewing. Staff access to submitted feedback differs from private history. |
| `services/ingest.py` | What happens after uploading? | Validates bytes and filename, persists and claims work, starts the parser and records success or failure. A separate queue service would scale better under sustained demand. |
| `services/extract.py` | How do scans become text? | pypdf reads layout, PDFium renders image-only pages and Tesseract reads English pixels. A subprocess sets limits. A stronger sandbox would isolate native parsers further. |
| `services/workflow.py` | When can a version go live? | Allowed transitions, workspace lock, unique live rule, size guard, atomic archival, seed and duplicate handling. A simple maximum revision query would leak drafts. |
| `services/retrieval.py` | Which index is safe to use? | Selects the permitted snapshot, fills missing embeddings, queries pgvector, handles optional Redis and checks prior subjects. Exact search is easy to inspect but grows with the collection. |
| `documents.py` | What is a passage? | Rule validation, immutable Passage, normalised digest, page-aware chunk generator and original plain parser. `yield` hands back one chunk per iteration. Online uploads use the worker. |
| `models.py` | Where does inference run? | Tokenizers, CPU ONNX sessions, normalised MiniLM embeddings, MS MARCO pair ranking, RoBERTa span scores and FLAN-T5 decoding. Local execution reduces data sharing at the cost of CPU and downloads. |
| `planning.py` | Is this one question or several? | Builds vocabulary, separates intents and finds shared subjects. Grammar rules are inspectable but can miss unfamiliar phrasing. |
| `search.py` | How are candidates selected? | Sparse and dense ranking, fusion, reranking, evidence fallback, timing and bounded generation. Separate stages let you locate a weak match. |
| `evidence.py` | Does the text support this specific ask? | Topic, attribute, alternatives, ambiguity and extractive reader checks. Conservative rejection reduces guessing and can miss true answers. |
| `attendance.py` | Is a percentage about attendance or marks? | Parses the scenario, distinguishes scope and reads the threshold from the retrieved placement rule. Domain assumptions limit transfer to unrelated tasks. |
| `thresholds.py` | Is a count above or below an explicit requirement? | Decimal comparisons with same-unit and uncertainty guards avoid letting generated prose do the arithmetic. |
| `answers.py` | How do explanations and citations combine? | Computes supported loan durations, time windows and notice comparisons, and combines independent answers while retaining unresolved parts. |
| `storage.py` | How do old tests work without web accounts? | The separate original repository supports isolated command-line experiments. It lacks the portal's identity layer and must stay outside public routes. |
| `corpus.py` | What does a demo contain? | Combines the original policy slips with additional labelled fictional revisions. Changing the corpus changes retrieval and the snapshot. |
| `__init__.py` files | Why are there small package files? | They organise imports under clausecheck, routes, services, tests and tools. Look in the named modules for behaviour. |

### Files outside the application package

| File | What to learn |
|---|---|
| `policies.py`, `catalog.py`, `lesson_01.py`, `my_turn.py`, `test_catalog.py` | Four policy examples, grouping by composite key, guided run, learner exercise and expected catalogue behaviour. Start here before inspecting the web code. |
| `configure.py`, `start.cmd`, `run_local.py` | Generate missing local values without printing passwords, choose a launch path on Windows and start Uvicorn with TLS. The local certificate expires and has no public trust chain. |
| `fetch_models.py`, `models.lock.json` | Resolve exact model files and verify sizes and hashes. A checksum detects changed bytes. It cannot judge model accuracy. |
| `seed_demo.py`, `samples/art-studio.txt` | Explicitly populate an empty Campus or practise one manual upload. No university policy is represented as genuine. |
| `migrations/env.py`, `migrations/versions/0001_campus.py`, `alembic.ini` | Connect Alembic to a database, select the version schema and install the first table layout. Future changes should be new migrations. |
| `Dockerfile`, `compose.yaml`, `deploy/initialize.sh` | Package the Python app, configure PostgreSQL, pgvector and Redis, and prepare the restricted database account on first boot. Volumes give persistence. |
| `deploy/ci.yaml`, `deploy/hosted.yaml`, `deploy/probe.py` | Expose a local-only test database port for CI, provide a separate hosted HTTPS configuration and verify the hosted health endpoint. |
| `web/index.html`, `web/theme.js`, `web/style.css`, `web/app.js` | HTML entry point, saved theme, responsive styles and DOM-based screen logic. Follow the fetch helper and inspect how plain text enters the page. Archived visual assets do not grant routes or access. |
| `evaluate.py`, `bench/*.tsv`, `reports/*.json` | Input questions and labels go into a reproducible runner. Saved reports include historical and current runs. A report does not rerun when a manager opens it. |
| `tests/transport.py`, `tests/test_campus.py` | Provide signed-in HTTPS fixtures and check authentication, recovery, permissions, document states, history, limits and isolation. |
| `tests/test_pipeline.py`, `test_mixed.py`, `test_understanding.py`, `test_attendance.py`, `test_limits.py` under `tests/` | Check the base pipeline, multi-part planning, ambiguity, placement cases, generic numbers and model-output restrictions. |
| `tests/postgres_smoke.py`, `tests/browser.py`, `tools/compose_checks.py` | Verify transactions and restarts in a disposable schema, exercise real browser workflows and coordinate both against a clean test installation. |
| `tools/scan.py`, `.github/workflows/checks.yml` | Check for secrets and automate lint, typing, tests, audits, evaluation and browser verification on a hosted runner. The workflow file alone proves no remote run. |
| `requirements*.txt`, `pyproject.toml` and ignore files | Record dependencies and tool settings and keep private or generated data out of source distributions. Environment files and downloaded models are local. |

## 30 viva questions with interview answers

Practise the answer before reading it. Give a direct answer, name the relevant module and offer one example. If you have not personally performed a check, describe what the automated test covers.

### Python and the backend

**1. What problem does ClauseCheck solve?**

It helps a student find an applicable policy and check the actual words, revision and page. When evidence is incomplete, the student can refer the question to staff. Publication controls prevent a draft from replacing an approved rule.

**2. Why use a dictionary and a tuple for the beginner catalogue?**

A dictionary gives expected constant-time lookup by key. A tuple of two strings groups a source and a section without collisions between two guides called Borrowing. The database adds workspace and revision constraints.

**3. What is the difference between print and return?**

`print` writes a representation to an output stream and normally returns None. `return` ends a function and supplies its result. A FastAPI handler must return its result so the framework can validate and serialise it.

**4. What is a Python decorator?**

It is syntax for applying a callable to a function or class when it is defined. A route decorator registers a function for a method and path. A timing decorator might instead return a wrapper, preserving metadata with functools.wraps.

**5. What is self and why use classes here?**

Self refers to the receiving instance. Catalogue keeps the database, model handles and a bounded cache on that instance. An Index keeps the permitted passages and associated ranker. This separates application state from search state.

**6. How is a generator useful?**

`chunk` uses yield to provide one passage at a time. A caller counting passages can iterate without allocating every object together. Building the full index still materialises passages and a matrix, so the entire pipeline is not streaming.

**7. What is a context manager?**

A with block calls entry and exit behaviour even when the block raises. Database transaction contexts commit on success and roll back on failure. That lets archiving and publishing act as a single change.

**8. Why use type hints and Pydantic together?**

Hints describe intent for readers, tools and framework introspection. Pydantic runs validation on incoming and outgoing data. It can reject an unexpected field or malformed UUID before the operation reaches SQL.

**9. Why use FastAPI? What alternative would work?**

Its typed endpoints, dependency injection and generated schema make API contracts easy to inspect. Django is useful when an integrated admin site and ORM dominate the project. Flask can work with added validation and authentication components.

**10. Why are the main search handlers synchronous?**

They call blocking SQL and model inference. FastAPI can run ordinary route functions in a thread pool. Changing the spelling to async would not make CPU inference faster. The application also caps concurrent inference to protect memory and latency.

### Retrieval and evidence

**11. What kind of RAG is this?**

The system combines sparse and dense retrieval, reranks a shortlist, checks support and uses extraction, quotation, calculation or bounded generation. Evidence comes from a versioned catalogue. Some requests end in clarification or abstention without generative output.

**12. How would you preprocess a new PDF?**

Validate its size, name, type and markers. Extract text page by page, use OCR on empty pages, preserve page boundaries, inspect the draft and publish only after review. Retain provenance when chunking. Complex tables and scans still require human checks.

**13. What is the difference between an embedding and an index?**

An embedding is a vector representing one input. An index organises many passages and their representations so a query can be compared with them. This project combines TF-IDF features and dense vectors for one authorised snapshot.

**14. Why combine lexical and semantic search?**

Lexical search preserves exact names and domain terms. Dense embeddings can find paraphrases. Reciprocal rank fusion combines positions across both lists without assuming raw scores share a scale. On a particular benchmark a single method may still win.

**15. Is this the same as ensemble learning?**

Both can combine several signals. Here fusion combines ranked lists without training a meta-model. In supervised ensembles, bagging averages learners fitted to resamples, boosting builds learners sequentially to correct errors and stacking learns a combiner using out-of-fold predictions. I would describe this implementation as hybrid retrieval with rank fusion.

**16. Why rerank if MiniLM already finds good matches?**

Independent embeddings are inexpensive to reuse. A cross-encoder can jointly examine the wording of a question and a candidate. It is more expensive and can sometimes push the right passage down. That is why the evaluation shows each stage separately.

**17. What does extractive QA do?**

It scores potential start and end positions within the provided passage and compares a span with the option of no answer. A valid span must occur in the text. The app may present a longer quotation so restrictions remain visible.

**18. Can the model invent a citation?**

The service builds citations directly from indexed passage metadata. Tests check text, identity, revision, section, chunk and page. A correct reference can still be irrelevant or omit an exception, so provenance alone does not establish correctness.

**19. How do you answer a multi-part question?**

The planner separates independent asks and carries shared subjects where justified. Each part is checked against the same snapshot. The user sees which parts were supported and which need clarification or staff help. A single overall answer can be partial.

**20. How do you handle exact thresholds?**

Read the operator and unit from evidence. Compare exact decimal values where supported. Equality passes “at least” and fails “more than”. Reject incompatible units or uncertain values. The success of one attendance condition cannot establish an overall placement decision.

### Security, operations and evaluation

**21. What is the difference between authentication and authorisation?**

Authentication establishes which account is present. Authorisation decides what that account can do to a particular resource. Checking only that a person is signed in would let one student use another student's question ID.

**22. Why filter before retrieval?**

A forbidden passage in a shortlist could affect scores, cached results, clarification options or a generated answer even if the final citation were hidden. SQL first filters workspace, status, active marker and audience. Vector queries are restricted to the resulting IDs.

**23. How does session security work?**

Argon2id checks passwords. A fresh random session ID goes into a Secure, HttpOnly, SameSite Strict cookie. SQL holds its digest and expiry. Logging out removes the session. Account access changes revoke sessions so the next request must authenticate again.

**24. What are CSRF, XSS and SQL injection?**

CSRF tricks a browser into making an unwanted request with cookies. The app verifies origin and an explicit request token. XSS runs malicious content as script. The client uses text nodes and a restrictive content security policy. SQL injection turns a value into query syntax. SQLAlchemy binds data as parameters.

**25. Why cannot a policy instruct the model to become an admin?**

A policy is untrusted data. A model can suggest supported text within a narrow interface. It has no account-management tool. Independent server code checks identities and permissions before retrieval and before any privileged change. A misleading document can still fool a human reviewer.

**26. What prevents a draft from overriding a live rule?**

Search requires a published active row. Publishing checks the highest released revision, serialises changes per workspace, archives any prior active row and activates the new one in one transaction. A unique constraint also prevents two active rules for one key.

**27. How would you recover from a parser crash or cache outage?**

An interrupted job can be reclaimed. Normal extraction errors become visible failed records, and the manager can submit a corrected revision. If Redis is unavailable after startup, ranking can be recalculated. A database outage is more serious because the server cannot reliably establish access or save state.

**28. What changed between 16/18 and 18/18?**

The earlier system declined two supported questions. The revised pipeline handles indirect references and uses a separately checked span reader when the ranker is uncertain. The historical report remains available. The challenge is now a regression set because it influenced development.

**29. How would you separate a retrieval problem from an answer problem?**

First check whether the right published passage was visible to the user. Then inspect its lexical, dense and reranked positions, the requested attribute, the span and the final citation. If the right text was retrieved yet a condition was lost, changing the vector index alone is unlikely to help.

**30. What would you change for a real university?**

Start with verified institutional identities and separate reviewers. Agree on retention, recovery and audit requirements. Evaluate on independently labelled policies and load-test with realistic concurrency. Only then choose whether to scale the queue, add approximate vector search or extend languages. Each change needs a measured benefit and regression checks.

## A 45-second introduction

> ClauseCheck is my university policy question-answering capstone. A student asks in English and can inspect the exact section, page and revision behind a response. The Python service filters permissions before combining keyword and embedding search. It reranks candidates and checks whether the text actually answers the question. For example, a bus-pass application rule cannot establish the fare. Managers review new revisions and respond to unresolved questions. I can demonstrate a mixed question, a safe refusal and a change in the published rule. The current evaluation covers fictional policies, so real campus deployment would need independently labelled examples and stronger identity controls.

Personalise the pitch. Explain the pieces you designed, tested or changed yourself and disclose AI-assisted development accurately. Do not claim real users, independently measured production accuracy, foundation-model training or a deployment you have not performed.

## Your last rehearsal

Close the guide. In three minutes draw Browser → session → permissions → search → evidence → history. Add a second path from upload to publication. Demonstrate the old version surviving a draft, a mixed question and a missing fare. Then pick a test, predict its result and read the assertion aloud. If you cannot explain one arrow, reopen that module and trace a single example. A good next Python exercise is to write the Lesson 1 function from memory and test an out-of-order revision.
