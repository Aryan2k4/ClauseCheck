# Lesson 1 · Which rule should a student see?

This is the original four-record exercise in isolation. The full application also includes retrieval, generation and an API. See [the guided project tour](TEACHING.md) to trace the same logic in the running application. The commands here run the introductory Python examples.

**Time** 40 minutes. **You need** Python 3.10 or newer, a text editor and the files in this folder. You can follow the traces on a tablet without running anything.

**The skill to practise**  Given unordered records, write Python that keeps the newest valid version of each rule. Explain why the code works when an older copy arrives last.

## 1. Start like an engineer · 5 minutes

A student asks how long they can keep a book. One librarian says 14 days. Another says 21 days. Both can show you a document. Before choosing an answer, establish which document applies, which rule it describes and which revision is current.

These are our fictional documents. Read each row as a slip of paper.

| Slip | Guide | Section | Version | Rule |
| --- | --- | --- | --- | --- |
| A | Library Guide | Borrowing | 2 | Return library books within 21 days. |
| B | Equipment Guide | Borrowing | 1 | Return borrowed cameras within 3 days. |
| C | Library Guide | Opening hours | 1 | The library opens at 9 AM on weekdays. |
| D | Library Guide | Borrowing | 1 | Return library books within 14 days. |

Our rules for this exercise are simple. Each section has its own positive whole-number versions. Higher versions replace lower versions of the same section. All versions are already effective. A real product might also need approval status, stable IDs, effective dates and withdrawals.

**Make a prediction.** If D arrives after A, does the book loan period change? Would you compare the version of a camera rule to the version of a book rule? Give a reason before reading on.

### How this connects to AI

Imagine a model receives only the sentence from D. It could faithfully quote “14 days” and still give bad advice. We can catch this problem before calling a model. Getting the right documents into a form the system can use is called *data ingestion*. Selecting the correct evidence to answer a question is called *retrieval*. We begin with ingestion.

## 2. Run your first program · 10 minutes

On Windows, open the ClauseCheck folder in File Explorer. Click the address bar, type `powershell` and press Enter. This opens a terminal in the right folder. Run these commands one line at a time.

```powershell
python --version
python my_turn.py
```

The first command displays your Python version. The second asks Python to execute a file. Open `my_turn.py` separately in a text editor to add code. Save the file, then run the same command again. If Windows only recognises `py`, use `py my_turn.py`. If the file cannot be found, run `Get-ChildItem` and look for the file name.

### One record

Type this example into a new practice file or trace it with your finger.

```python
rule = {
    "source": "Library Guide",
    "section": "Borrowing",
    "version": 2,
    "text": "Return library books within 21 days.",
}
print(rule["version"])
```

The output is `2`.

| Code | What Python does | Why use it here? |
| --- | --- | --- |
| `rule =` | Gives the resulting object the name rule. | We can refer to the whole slip in one word. |
| `{...}` | Builds a dictionary of keys and values. | A named field makes the record easier to read than four unexplained positions. |
| `"source": "Library Guide"` | Associates the key source with a string. | We can identify the guide later when citing it. |
| `"section": "Borrowing"` | Stores a second label. | One guide can contain many rules. |
| `"version": 2` | Stores an integer. | We compare revision numbers numerically. The string comparison `"10" > "2"` is False because the first characters are compared. The integer comparison `10 > 2` is True. |
| `"text"` | Stores the words of the rule. | We can show the exact evidence, including the unit “days”. |
| `rule["version"]` | Looks up the value under a key. | It retrieves a number we can compare. |

### Several records

In [policies.py](policies.py), `RULES` is a list. Square brackets around several values create a list. Square brackets after a name select an item. Python counts list positions from zero.

```python
from policies import RULES

first = RULES[0]
print(first["source"])
print(first["version"])
print(first["text"])
```

The import brings the list from another Python file into this one. The assignment reads the first dictionary from the list. Each print accesses a different key of that dictionary.

```text
Library Guide
2
Return library books within 21 days.
```

Read `RULES[0]["text"]` in two moves. Select slip A, then read its text. `RULES[0]` and `first` refer to the same dictionary. Editing `first["text"]` would change the list’s first record. In the demo we use `first.copy()` to make our broken test cases without editing the original. A shallow copy is enough here because these fields are strings and integers.

**Your turn.** Try exercise 1 in [my_turn.py](my_turn.py). Print the camera sentence with a single line of Python. Then try exercise 2. Do not change [policies.py](policies.py) to make a test pass.

## 3. Pick the current rule · 10 minutes

### The first bug an interviewer might introduce

```python
from policies import RULES

wrong = {}
for rule in RULES:
    wrong[rule["section"]] = rule["text"]
print(wrong["Borrowing"])
```

The output is “Return library books within 14 days.” This program has two independent problems.

1. A and B share the heading Borrowing. Saving B under that heading overwrites the book rule with a camera rule.
2. D arrives last. Unconditional assignment gives the older record the final word.

Fix one problem at a time. Use a pair of values to identify the rule. Then compare versions before replacing a saved rule.

### Why use a tuple?

```python
book_key = ("Library Guide", "Borrowing")
camera_key = ("Equipment Guide", "Borrowing")
print(book_key == camera_key)
```

This prints `False`. A tuple bundles the two labels into one dictionary key. The tuple is hashable here because both labels are strings. A list such as `["Library Guide", "Borrowing"]` cannot be a dictionary key. A tuple containing a list would fail too.

*Hinglish cue.* Guide aur section se pata chalta hai **kaunsa rule** hai. Version se pata chalta hai **usi rule ki kaunsi copy nayi** hai. Jo file last mein aayi, zaroori nahi woh latest ho.

**Pause for exercise 3.** Try writing the loop in `pick_current`. Start with an empty dictionary. For each row, decide whether the key is new or a newer version has arrived. Turn on the four practice checks in the file when ready.

### Worked solution for clean inputs

This compact teaching example assumes every row is complete and no two copies of a revision disagree. The full implementation adds those checks.

```python
from policies import RULES


def pick_current(rows):
    current = {}
    for rule in rows:
        key = (rule["source"], rule["section"])
        previous = current.get(key)
        if previous is None or rule["version"] > previous["version"]:
            current[key] = rule
    return current


result = pick_current(RULES)
print(len(result))
print(result[("Library Guide", "Borrowing")]["text"])
```

Expected output

```text
3
Return library books within 21 days.
```

| Expression | What happens |
| --- | --- |
| `def pick_current(rows)` | Defines a function. The indented body waits for a call. The parameter rows receives the input list. |
| `current = {}` | Creates a fresh dictionary for this call. Each key will have one current rule. |
| `for rule in rows` | Visits one record per pass. At the start of the second pass, rule refers to the camera record. |
| `key = (...)` | Builds the pair that identifies a section across revisions. Putting version in this key would give A and D different places, keeping both as current. |
| `current.get(key)` | Returns the previously saved dictionary, or None if the pair has never appeared. Bracket lookup on a missing key would raise KeyError. |
| `previous is None or ...` | Python checks the left side first. If it is True, the whole condition is True and the right side is skipped. This is short-circuiting. It protects us from indexing None. |
| `rule["version"] > previous["version"]` | If an entry exists, only a higher revision can replace it. |
| `current[key] = rule` | Saves the full record, preserving its citation and text. |
| `return current` | Gives the finished dictionary to the caller. It lines up with for so all rows get a chance. Returning inside the loop would stop after A. |

**Your print-versus-return checkpoint.** If the last line were `print(current)`, it would display the dictionary. The function would then finish with an implicit return value of None. The caller’s `len(result)` would raise TypeError. A backend needs the returned data to construct a response.

### Trace the changing dictionary

| Processed | Book loan | Camera loan | Library opening | Decision |
| --- | --- | --- | --- | --- |
| Nothing | — | — | — | Start empty |
| A | 21 days | — | — | Add the first key |
| B | 21 days | 3 days | — | Same heading, different guide |
| C | 21 days | 3 days | 9 AM weekdays | Same guide, different heading |
| D | 21 days | 3 days | 9 AM weekdays | Skip because 1 is smaller than 2 |

Try D first and A last. You temporarily keep 14 days, then replace it with 21 days. The operations differ, yet the final set of current rules is the same. The display order of dictionary entries can differ.

## 4. Trust the data only after checking it · 10 minutes

Run the demonstration and the reference tests in the project folder.

```powershell
python lesson_01.py
python -m unittest -v
```

The demonstration uses `print` so you can see the decisions. The tests compare returned values with expectations. The tests exercise [catalog.py](catalog.py). They do not grade your unfinished practice function. Its own checks are in `my_turn.py`.

### Read the real implementation in three passes

**Pass 1 · clean_rule, lines 4–21.** This function builds a new record. It checks that the input is a dictionary. For source, section and text it reads the value, verifies that it is a string and strips only leading and trailing whitespace. A missing field returns None from get. A string of spaces becomes empty after strip. Both fail validation.

```python
if not isinstance(value, str) or not value.strip():
    raise ValueError(f"{field} must be nonblank text")
```

Read `not` as reversing a yes/no answer. If value is None, the first part is True and the strip call is skipped. The f-string inserts the field name into the error message. The keyword `raise` stops ordinary processing and reports a problem to the caller.

One more trap is `True`. Python treats a Boolean as a kind of integer. `isinstance(True, int)` is True. For this exercise, `type(version) is int` requires a plain integer and excludes booleans. Versions must be at least 1.

**Pass 2 · build_catalog, lines 24–61.** The full implementation keeps two dictionaries and a decision list.

| Name | Example key or item | Question it answers |
| --- | --- | --- |
| current | `("Library Guide", "Borrowing")` | Which version should the student see? |
| seen_text | `("Library Guide", "Borrowing", 2)` | Has this exact revision already appeared with different words? |
| decisions | `"SKIP OLDER"` | Why did the program keep or ignore this input? |

The function uses `enumerate(rows, start=1)` to give each input a human-readable row number. A `try` block calls the validator. An `except ValueError` block adds the row number before raising the error again. Keeping the original error as the cause helps with debugging.

An exact duplicate gets a decision and `continue` skips to the next input. A conflicting sentence with the same source, section and version stops the batch, even if another version exists. Choosing whichever conflicting sentence arrived first would make the result depend on arrival order.

**Our publishing decision.** Reject a malformed or conflicting batch as a unit. We do not silently skip a broken revision 3 and present revision 2 as though it were known to be current. This conservative choice can delay unrelated updates. A larger service could isolate affected sections, keep an audit trail and ask a reviewer to resolve conflicts. That capability is future work.

**Pass 3 · lookup, lines 64–71.** A lookup asks for a guide and heading, trims surrounding spaces and checks for an exact match. For a known key it returns the sentence with a citation. For an unknown key it returns None. The demo decides how to display that absence. A natural-language question like “When is my camera due?” still needs a search step.

### What the tests prove

| Test | Why it matters |
| --- | --- |
| All 24 orderings | There are 4 choices for the first slip, then 3, then 2, then 1. All 24 orders should select the same records. |
| Version 10 versus 2 | The selection compares integers correctly. |
| A duplicate | Reprocessing the same slip should preserve the catalogue. |
| A conflict | A revision cannot silently change its meaning. |
| Blank text, missing fields, invalid version | Bad records must be visible to the person fixing the data. |
| Unknown heading | No evidence means no supported answer. |
| Original record unchanged | Cleaning a copied record preserves the raw input. |

**Honest limits.** Comparing exact, case-sensitive labels will miss a renamed guide. No code checks whether a policy is genuinely official or legally effective. These tests demonstrate the behaviour of our small, fictional data model. They say nothing about the accuracy of a future AI model.

## 5. Practise the project round · 5 minutes

**Manager**  How can you tell the old policy will never replace the newer one?

**English answer**  “After each step, the catalogue holds the highest revision seen so far for each guide and section. A new key gets its first record. For an existing key I replace the record only when the new version is higher. I checked all 24 orderings of the four example records.” Use the last sentence once you have run and understood the test.

**Manager**  Why keep a separate record of versions?

**English answer**  “I need one key to find the current rule and another to detect conflicting copies of a particular revision. Without the second check, an older conflict could disappear once the newest version was selected.”

**Manager**  What does it cost?

**English answer**  “For n records, assuming bounded field sizes and usual dictionary performance, I make one pass in expected O(n) time. The basic solution keeps one entry per distinct section. The full version also keeps revision text and a decision for each input, so its additional space is O(n) in the worst case.” Long text adds work for cleaning and comparing characters.

**Manager**  Is this RAG yet?

**English answer**  “I have a validated set of records and an exact lookup with citations. The next step is to retrieve passages from a free-text question. Then I can pass evidence to a language model and evaluate whether the answer is supported.”

### Exit challenge

Imagine a fifth slip for Library Guide, Borrowing, version 3, with a loan period of 28 days. Predict the new rule count, sentence and decision. Now change only its version to 2. Explain what should happen and why. Give your answer before running the code.

Move on when you can write the small loop from memory, trace it with D first, explain the two different keys and say what happens to an unsupported request.
