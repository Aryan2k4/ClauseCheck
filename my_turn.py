"""Your practice area. Run with python my_turn.py. Editing this file is safe."""

from policies import RULES

# First predict these three lines. Check your predictions by running the file.
first = RULES[0]
print(first["source"])
print(first["version"])
print(first["text"])

# Try 1. Print the sentence on slip B using RULES and a numeric position.
# Write your line here.

# Try 2. Use a for loop to print only the two Borrowing sentences from
# the Library Guide. Read both the source and the section before printing.
# Write your loop here.


# Try 3. Assume all four inputs are clean. Complete the function without
# sorting. Return a dictionary of the newest rule for each guide and heading.
def pick_current(rows):
    current = {}
    # Write your loop here.
    return current


# Change False to True when you want to check your own loop.
check_my_loop = False
if check_my_loop:
    expected = {
        ("Library Guide", "Borrowing"): RULES[0],
        ("Equipment Guide", "Borrowing"): RULES[1],
        ("Library Guide", "Opening hours"): RULES[2],
    }
    for label, rows, target in [
        ("Arrival order", RULES, expected),
        ("Reverse order", RULES[::-1], expected),
        ("Empty list", [], {}),
        ("Exact duplicate", RULES + [RULES[0]], expected),
    ]:
        result = pick_current(rows)
        if result == target:
            print(label, "PASS")
        else:
            print(label, "TRY AGAIN")
            print("You returned:", result)
            print("Expected:", target)
