"""Run with python lesson_01.py from the ClauseCheck folder."""

from catalog import build_catalog, lookup
from policies import RULES


def show_decisions(rows):
    current, decisions = build_catalog(rows)
    for row, action in zip(rows, decisions, strict=True):
        print(row["source"], "/", row["section"], "v", row["version"], "->", action)
    print("Number of current rules:", len(current))
    return current


def main():
    print("1. Read one slip")
    first = RULES[0]
    print(first["text"])
    print("Number of slips:", len(RULES))

    print("\n2. Process the slips in arrival order")
    current = show_decisions(RULES)

    print("\n3. Look up a guide and a heading")
    for source, section in [
        ("Library Guide", "Borrowing"),
        ("Equipment Guide", "Borrowing"),
        ("Library Guide", "Opening hours"),
        ("Library Guide", "Late fees"),
    ]:
        answer = lookup(current, source, section)
        if answer is None:
            print("No matching rule for", source, "/", section)
        else:
            print(answer)

    print("\n4. Reverse the arrival order")
    backwards = RULES[::-1]
    other = show_decisions(backwards)
    print("Same current rules?", current == other)

    print("\n5. What happens if we receive another copy of A?")
    _, actions = build_catalog(RULES + [first])
    print("Decision for the extra slip:", actions[-1])

    print("\n6. Three separate batches we must reject")
    missing = first.copy()
    del missing["source"]
    blank = first.copy()
    blank["text"] = "   "
    conflict = first.copy()
    conflict["text"] = "Return library books within 30 days."
    for bad_row in [missing, blank, conflict]:
        try:
            build_catalog([first, bad_row])
        except ValueError as error:
            print("Rejected:", error)


if __name__ == "__main__":
    main()
