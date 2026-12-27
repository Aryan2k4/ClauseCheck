"""Run all tests with python -m unittest -v."""

import unittest
from copy import deepcopy
from itertools import permutations

from catalog import build_catalog, clean_rule, lookup
from policies import RULES


class CatalogTests(unittest.TestCase):
    def test_all_24_orders_produce_the_same_three_rules(self):
        expected = {
            ("Library Guide", "Borrowing"): RULES[0],
            ("Equipment Guide", "Borrowing"): RULES[1],
            ("Library Guide", "Opening hours"): RULES[2],
        }
        for rows in permutations(RULES):
            with self.subTest(rows=rows):
                current, decisions = build_catalog(rows)
                self.assertEqual(current, expected)
                self.assertEqual(len(decisions), 4)

    def test_order_changes_the_work_but_not_the_answer(self):
        a, _, _, d = RULES
        self.assertEqual(build_catalog([a, d])[1], ["ADD", "SKIP OLDER"])
        self.assertEqual(build_catalog([d, a])[1], ["ADD", "REPLACE"])

    def test_empty_input(self):
        self.assertEqual(build_catalog([]), ({}, []))

    def test_newest_revision_is_numeric(self):
        newer = dict(RULES[0], version=10, text="New approved sentence.")
        current, _ = build_catalog([newer, RULES[0]])
        self.assertEqual(current[("Library Guide", "Borrowing")], newer)

    def test_duplicate_does_not_add_an_entry(self):
        current, actions = build_catalog([RULES[0], RULES[0].copy()])
        self.assertEqual(len(current), 1)
        self.assertEqual(actions, ["ADD", "SKIP DUPLICATE"])

    def test_missing_fields_are_reported(self):
        for field in ["source", "section", "text", "version"]:
            with self.subTest(field=field):
                row = RULES[0].copy()
                del row[field]
                with self.assertRaisesRegex(ValueError, "Row 2: " + field):
                    build_catalog([RULES[0], row])

    def test_wrong_type_or_blank(self):
        for field in ["source", "section", "text"]:
            for bad in ["", "   ", "\t\n", None, 21, []]:
                with self.subTest(field=field, value=bad):
                    row = RULES[0].copy()
                    row[field] = bad
                    with self.assertRaisesRegex(ValueError, field):
                        build_catalog([row])
        with self.assertRaisesRegex(ValueError, "dictionary"):
            build_catalog(["a sentence"])

    def test_rejects_invalid_versions_and_booleans(self):
        for bad in [True, False, 0, -1, None, "2", 2.0]:
            with self.subTest(value=bad):
                with self.assertRaisesRegex(ValueError, "version"):
                    build_catalog([dict(RULES[0], version=bad)])

    def test_same_revision_cannot_have_two_texts_even_if_old(self):
        a, _, _, d = RULES
        other = dict(d, text="Contradictory sentence.")
        for rows in permutations([a, d, other]):
            with self.assertRaisesRegex(ValueError, "conflicting text"):
                build_catalog(rows)

    def test_trimming_keeps_the_original_unchanged(self):
        source = dict(RULES[0], source="  Library Guide ", text="  Keep  two spaces.  ")
        before = deepcopy(source)
        cleaned = clean_rule(source)
        self.assertEqual(cleaned["source"], "Library Guide")
        self.assertEqual(cleaned["text"], "Keep  two spaces.")
        self.assertEqual(source, before)
        self.assertIsNot(cleaned, source)

    def test_missing_heading_gives_no_answer(self):
        current, _ = build_catalog(RULES)
        self.assertIsNone(lookup(current, "Library Guide", "Late fees"))

    def test_exact_quotation_and_citation(self):
        current, _ = build_catalog(RULES)
        self.assertEqual(
            lookup(current, "Library Guide", "Borrowing"),
            "Return library books within 21 days. [Library Guide, Borrowing, revision 2]",
        )
        self.assertEqual(
            lookup(current, "Equipment Guide", "Borrowing"),
            "Return borrowed cameras within 3 days. [Equipment Guide, Borrowing, revision 1]",
        )
        self.assertEqual(
            lookup(current, "Library Guide", "Opening hours"),
            "The library opens at 9 AM on weekdays. [Library Guide, Opening hours, revision 1]",
        )


if __name__ == "__main__":
    unittest.main()
