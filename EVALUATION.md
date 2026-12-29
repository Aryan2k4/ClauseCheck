# Evaluating ClauseCheck

The original challenge run passed **16 of 18** questions. It declined two questions for which the library contained an answer. The current run passed **18 of 18**, including seven correct refusals. The queries, expected sections and required phrases stayed the same. These are regression results on fictional guides. New questions still need independent evaluation.

As a manager, open [Evaluation](http://127.0.0.1:8772/#evaluation) and switch between **Challenge before** and **Advanced challenge**. Expand a case to read the saved result. **Try this question** runs a fresh query against your current documents and models.

| Run | Purpose | Supported questions passed | Unsupported questions declined | Total |
|---|---|---:|---:|---:|
| [Development](reports/dev.json) | Initial evidence checks | 10/10 | 5/5 | 15/15 |
| [First evaluation](reports/first-run.json) | Historical first use of the 30-question set | 19/21 | 9/9 | 28/30 |
| [Regression](reports/holdout.json) | Current pipeline on the same 30 questions | 21/21 | 9/9 | 30/30 |
| [Challenge before](reports/challenge-before.json) | Historical run before independent reading | 9/11 | 7/7 | 16/18 |
| [Challenge](reports/challenge.json) | Current pipeline on the same 18 questions | 11/11 | 7/7 | 18/18 |

## Additional questions and citation checks

One hosted CI run declined a study-room paraphrase that passed locally. To reduce sensitivity to wording, a positive reader margin below the acceptance threshold now triggers a second reading with normalised case and trailing punctuation. It must return the identical passage span and clear the original threshold. A negative margin, changed span or second weak score cannot confirm the passage. This is a consistency check using the same model. It does not provide independent evidence.

The 16 questions in [the additional set](bench/independent.tsv) were written for this implementation after the previous development cycle. They cover ten supported and six unsupported requests on the same fictional documents. All 16 passed this run. These are author-written cases, without independent human adjudication. Keep them for regression. The filename is a split identifier, not a certification.

The evaluator now matches each returned citation against the indexed passage ID, source, section, page, chunk, version and full text. The 52 citations on the four current sets matched exactly. This tests provenance. A relevant quotation may still omit necessary context or come from an inaccurate source. Mean reciprocal rank at three averages 1, 1/2, 1/3 or zero for the correct section at ranks one, two, three or lower. It uses supported cases only. The challenge achieved 0.9545. Timings vary across hardware.

## Why the two refusals happened

**Where can my classmates reserve a place to study together?**

Both searches and the cross-encoder ranked Library Guide / Study rooms first. Its original rerank score was −3.268, below the zero cutoff. A separate extractive reader now checks whether an answer is present inside the actual candidate text. It found the reservation channel. The app quotes the full rule, including the two-hour limit. Asking for room capacity instead is a different question. A time limit cannot establish a room's capacity.

**I forgot my password. Where do I request another one?**

The semantic search ranked IT Services / Password reset first. The original cross-encoder preferred Student Services / Replacement ID and gave both candidates negative scores. The planner now resolves a replacement reference to the object in the preceding statement. A retry must match a strong candidate from the original semantic search. The reader confirms that the passage contains a response. The citation shows the account recovery link on the student portal and its 15-minute expiry.

## How to inspect the decision

The ranking chart measures the original question before any reformulation or reader review. Only questions with a correct source enter this table.

| Method | Right section ranked first | Right section in first three |
|---|---:|---:|
| TF-IDF | 7/11 | 10/11 |
| MiniLM dense search | 11/11 | 11/11 |
| Fusion and cross-encoder | 10/11 | 11/11 |

A high rank only means one passage scored better than others. A relevant passage can still omit a requested price, exception or deadline. The usual evidence check requires rerank score ≥ 0 and cosine similarity ≥ 0.26. The separate reader path is for uncertain open questions. It requires term overlap, cosine similarity ≥ 0.40 and a valid span that scores at least 1.0 above the no-answer alternative. These are raw score differences. They have no percentage interpretation. Topic and attribute checks apply to the original question. A timeout or runtime error during a secondary check cannot authorize an answer.

The script compares the first citation's guide and section with the expected pair, then checks required case-insensitive substrings. Unsupported questions must return the unsupported status. A passing substring check cannot establish that every condition was explained. The historical first evaluation demonstrates this problem with an incomplete list of exam documents and an omitted repair portal. Current answers favour complete quotations when a shortened answer could leave out a requirement.

## Testing ambiguity separately

The 18-question benchmark does not measure general conversational ability. [Additional tests](tests/test_understanding.py) check a different set of behaviours.

- An unspecified renewal produces choices based on active policy sections. Choosing a topic should resolve it and preserve other parts of a mixed question.
- With two borrowed objects, a singular reference prompts a choice while a plural reference asks about both.
- Two new permit policies in a single guide require disambiguation. A separate revised policy changes a replacement location. These test data are created in an isolated database.
- Confident invented spans, low reader scores, missing attributes and simulated model errors must not generate citations.

The planner uses local models, English grammar patterns and conservative arithmetic. It may misread a new phrasing or overlook an implied condition. Collect new human-written questions and label them before running further experiments. Keep new evaluation data separate from development examples and report false answers alongside correct refusals.

## Timing and reproduction

The current challenge run recorded a median of 43.3 ms and a 95th percentile of 107.5 ms. These measurements start after index creation and end when the answer is constructed. They exclude startup, telemetry, networking and rendering. Additional reading costs CPU time. No external model API is called during inference.

Run `python evaluate.py --split challenge --output runtime/my-run.json` in the prepared Python environment. This uses a new in-memory database seeded from the repository. User documents do not enter this benchmark. Repeat with `dev` or `holdout`. Compare status, provenance and required details before comparing timings across computers.
