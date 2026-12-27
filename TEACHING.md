# Learn ClauseCheck by following one question

Start with the running app at https://localhost:8771/ after signing in with the fictional demo enabled. Keep this guide beside it. If you are studying on a tablet, read the examples and predict the outputs on paper. The application runs on your computer.

## Your first 40 minutes

| Time | Do this | Say it in your own words |
|---|---|---|
| 0–5 min | Ask the library question below. Open the cited text. Managers can inspect both revisions in Documents. | Why would a believable answer of 14 days be wrong? |
| 5–15 min | Open [policies.py](policies.py). Predict the output of the first three lines in [my_turn.py](my_turn.py). | What is a list, a dictionary and a key? |
| 15–25 min | Trace four records with [Lesson 1](LESSON_01.md). Reverse their order. | Which fields identify a rule? Which field tells us whether to replace it? |
| 25–35 min | Ask about a late fee, then compare the AI and quotation modes. Expand **Inspect retrieval**. | How does a possible match differ from evidence? |
| 35–40 min | Close the code and explain the request to a project manager. | Give the data problem, your decision, a test and a limitation. |

## Stop 1 · Understand the product

Ask **How long can I keep a library book?**

A book is due within 21 days. The supporting sentence is “Return library books within 21 days.” The guide and section are Library Guide and Borrowing. The current revision is 2. Revision 1 said 14 days. If the system searched every uploaded version, both sentences could look equally relevant.

*Hinglish.* Pehle sahi rule select karo. Agar purani policy model ko doge, toh woh usko bilkul sahi quote karke bhi galat advice de sakta hai.

There are two separate jobs. Preparing the collection happens when a guide is imported. Answering happens when a student asks a question. We avoid re-reading every PDF for every question.

## Stop 2 · Start with plain Python

A list is an ordered collection. A dictionary is one record with labelled values. A tuple groups values into a fixed sequence. Here we use a pair of strings as a dictionary key.

```python
from policies import RULES

book = RULES[0]
key = (book["source"], book["section"])
print(key)
print(book["version"])
```

This prints `('Library Guide', 'Borrowing')` followed by `2`. Position zero selects the first dictionary. The square brackets after book select one field. The comma in the parentheses combines two strings. Both strings are hashable, so their tuple can be a dictionary key.

Why use two fields? Equipment Guide also has a Borrowing section. Why leave version out? A change to a loan period should replace the answer shown for the same rule. We still record the full three-part key in history to catch two different texts claiming to be the same revision.

### Read this loop like a story

```python
from policies import RULES


def latest(rows):
    current = {}
    for row in rows:
        key = (row["source"], row["section"])
        previous = current.get(key)
        if previous is None or row["version"] > previous["version"]:
            current[key] = row
    return current


result = latest(RULES)
print(len(result))
print(result[("Library Guide", "Borrowing")]["text"])
```

The function returns three current entries from the four slips. The loop reads a record and asks if it has seen the key before. On a missing key, get returns None. Python sees that the left side of or is true and skips the right side. This prevents it from trying to index None. On a known key, the comparison matters. A newer version replaces an earlier version.

**Your earlier print-versus-return question.** If you change the last line inside the function to `print(current)`, the terminal shows a dictionary. The function then finishes with None. The caller's `len(result)` fails. A backend needs a returned object that the next function can use.

The real [catalog.py](catalog.py) adds input checks, a duplicate detector and a decision log. Read clean_rule first, then build_catalog. The four-slip example stays small because it is easier to see one mistake at a time.

## Stop 3 · Follow a file into the database

Open [documents.py](clausecheck/documents.py). A policy is a record with required fields. Pydantic describes their types and limits. Strict validation rejects a version of True even though Python treats bool as a subclass of int.

If you upload a PDF, the parser extracts text from each page. The splitter walks up to 100 words at a time. It carries the last 20 words into the next passage on the same page. For 180 words that gives positions 1–100 and 81–180. An overlap protects a sentence near a cut, at the cost of duplicate work. Page boundaries are preserved so the citation can point back to the right page.

The isolated evaluation uses [storage.py](clausecheck/storage.py). A transaction is a group of changes that commit together or roll back together. Look at Repository.publish. It validates each record, compares revisions, prepares a replacement search index and commits. A failed change leaves the previous usable catalogue in place. The portal uses [workflow.py](clausecheck/services/workflow.py). It checks publication state and audience first. A manager can inspect archived revisions under Documents.

### A SQL exercise

Run `docker compose exec db psql -U campus_app -d campus` in the project folder. In the database prompt, use this read-only query.

```sql
SELECT source, section, MAX(version) AS current_version
FROM policy_documents
WHERE status = 'published' AND workspace = 'public'
GROUP BY source, section
ORDER BY source, section;
```

GROUP BY puts versions of one section together. MAX picks the highest number. This query returns the version number only. To retrieve its sentence, join the result back to policy_documents on workspace, document, section and version. Type `\q` to exit.

## Stop 4 · How the computer finds relevant words

Open **Inspect retrieval** below the book answer. Every candidate shows four search scores. A fifth score appears for a successful reader check. They answer different questions.

1. **TF-IDF** measures the importance of matching words and consecutive word pairs. A rare term helps more than a word found everywhere. “Book” and “books” can still count as different tokens.
2. **Embedding** is a list of numbers a trained model produces for text. Here MiniLM produces 384 numbers. The code averages the token vectors while ignoring padding, then scales the result to length one. For vectors of length one, their dot product equals cosine similarity. Similar meanings can match even with different wording.
3. **Fusion** combines positions in the two result lists. In [search.py](clausecheck/search.py), first place contributes 1 divided by 31. Second place contributes 1 divided by 32. A passage ranked first by one method and second by the other receives about 0.0635. We combine positions because raw scores have different scales.
4. **Rerank** comes from a cross-encoder. It reads the question and one candidate together. It examines the top ten fused candidates plus any of the top three semantic hits that fell outside those ten. A high logit signals a stronger match. A logit is not a probability or a guarantee that the answer is correct.

5. **Reader margin** is an extra check for uncertain open questions. A separate local model scores where an answer could begin and end in a passage. It also scores a special token for “no answer”. Subtracting the no-answer score from the best valid span score gives the margin. A larger positive value provides more support. We still check the topic, requested attribute and exact source text. The app quotes the complete rule so any extra conditions stay visible.

*Hinglish.* Pehla search possible pages dhoondhta hai. Reranker har shortlisted passage ko question ke saath dobara padhta hai. Last mein evidence check decide karta hai ki answer dena chahiye ya nahi.

## Stop 5 · See where AI is used

RAG stands for retrieval-augmented generation. Retrieval finds the evidence. The program puts the selected evidence and question into a prompt. The FLAN-T5 language model then proposes a short answer. We use a small local model for a reproducible CPU demo.

Open [models.py](clausecheck/models.py). The tokenizer turns text into integer IDs. The encoder converts those IDs to context representations. The decoder produces scores for the next token. Greedy decoding chooses the highest scoring token, adds it to the output and repeats until an end token or a limit of 28 new tokens.

The generator cannot create a source ID. The application builds citations from the selected database passage. The answer checker accepts a whole phrase found in that passage. It prefers the complete source for negation, missing numbers or lists of requirements. If generation takes too long or fails, the application falls back to an exact quotation. An exact phrase can still be incomplete. The exam admission example below shows why.

### Compare four responses yourself

| Question | What the service should do | What to explain |
|---|---|---|
| How long can I keep a library book? | Return 21 days or the supporting sentence. | The model may shorten the sentence, but the evidence remains visible. |
| Can I register for placements with 72% attendance? | Compare 72 against the stated minimum of 75. | Python performs this narrow comparison. It makes no decision about other requirements. |
| What is the price of a bus pass? | Decline because the guide has no price. | Knowing where to apply does not tell us the cost. |
| Which documents must I show to enter an exam hall? | Show the printed admit card and valid student ID. | Dropping either requirement makes an incomplete answer. |

## Stop 6 · Understand the API

A client asks a server to perform a task. Our browser sends a POST request to `/api/ask`. JSON is text that represents structured data. Submit this question using Ask. Inspect the request and response in the browser network panel. The authenticated browser also sends its cookie and CSRF header.

```json
{"question":"How long can I keep a library book?","mode":"local"}
```

Find status, answer, method, citations and candidates in the response. A candidate is a possible result. A citation is the record the answer actually relied on. Change the question to an empty string. That gives 422 because the input is invalid. A valid question about an undocumented fine returns 200 with status unsupported. The service did its job by recognising missing evidence.

**Your decorator question.** In [questions.py](clausecheck/routes/questions.py), the line `@router.post("/ask", response_model=Answer)` registers the following Python function as the handler. FastAPI uses the input model to validate the request and the response model to check the result. In [models.py](clausecheck/models.py), `@lru_cache(maxsize=1)` stores a loaded model bundle for reuse.

**Your self question.** In `self.matrix`, self refers to one Index object. That object holds the vectors for one snapshot. When a new revision is accepted, a new Index object owns a different matrix. A query already working with the old snapshot can finish with internally consistent citations.

## Stop 7 · Test and defend the project

Open [the evaluation notes](EVALUATION.md). The most useful number is not always the largest one. In the original challenge, all eleven answerable questions had the correct section somewhere in the top three, yet only nine passed the answer checks. The new reader and reference handling recovered both false refusals. The same questions now serve as regression checks. For a fresh evaluation, collect different questions before tuning again.

**Interview exercise.** Pretend the interviewer asks, “Why didn't you just send an entire PDF to a model?” Explain how extracting once, choosing the current version and retrieving passages reduces irrelevant context, preserves source references and avoids paying the same processing cost repeatedly. Mention what might be lost when an answer requires multiple passages.

### Five follow-ups to practise aloud

1. What would break if you used only the heading as the dictionary key?
2. How would you test the difference between a duplicate and a conflict?
3. What happens when an older file arrives after a newer one?
4. Why did the system decline the group study question despite finding the right section?
5. How would you compare a simpler dense-only search against the full pipeline?

For each answer give a decision, one example and one limitation. Explain which parts were generated with assistance and which decisions or experiments you can independently reproduce.

## Suggested next sessions

Spend 40 minutes tracing Python and another 40 on HTTP and SQL. Then spend 50 minutes comparing retrieval methods and 30 minutes reading the failed evaluations. Use the final 20 minutes of a three-hour session to give a live demo without notes. Revisit the parts where you needed to read the answer.

