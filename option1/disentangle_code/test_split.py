"""Outcome-free split checks with synthetic stem/variant pairs only."""
from unittest import TestCase
from protocol import digest
from split_utils import assignments, form, links, near, order, roster


def row(stem, variant=""):
    return dict(problem=stem, transfer_problem=variant)


def sample(n=130):
    # Pseudowords with no numeric or one-letter tokens for collision-free fixtures.
    def word(i):
        return "".join(chr(97+int(c, 16)) for c in digest(str(i))[:22])
    return {i: row(word(i), word(i+n)) for i in range(n)}


class NearDuplicates(TestCase):
    def test_variable_and_number_masking(self):
        self.assertEqual(near(form("Compute $3x + 6$."), form("COMPUTE ８y + 2")), "template")

    def test_number_words(self):
        self.assertEqual(near(form("Choose eight eggs from two boxes"),
                              form("Choose 4 eggs from 6 boxes")), "template")

    def test_latex_whitespace(self):
        self.assertEqual(near(form(r"Evaluate $\left(\dfrac{2}{5}\right)$"),
                              form(r"Evaluate (\frac{3}{7})")), "template")

    def test_only_diagram(self):
        self.assertTrue(form("[asy]draw(origin--X);[/asy]").shape)

    def test_diagram_boilerplate(self):
        self.assertEqual(near(form("Find the area [asy]draw(origin--X);[/asy]"),
                              form("Find the area [asy]draw(A--B);[/asy]")), "template")

    def test_minor_rewording(self):
        self.assertIsNotNone(near(form("Find the larger root of the quadratic equation x^2-x+7=0"),
                                  form("Find the bigger root of this quadratic equation y^2-y+2=0")))

    def test_embedded_stem(self):
        short = "Two committees of equal size are formed from the original study group."
        longer = "There are several steps here. " + short + " Count the possible divisions of the class."
        self.assertTrue(near(form(short), form(longer)))

    def test_unrelated(self):
        self.assertIsNone(near(form("What is the median height?"), form("Compute cos(x+y).")))

    def test_cross_side_chain(self):
        x = "How many committee chairs remain?"
        y = "Find the perimeter of an ellipse."
        tasks = {0: row(x), 1: row(y, x), 2: row("Determine the set of primes.", y)}
        self.assertEqual(links(tasks), [[0, 1, 0, 1, "template"], [1, 2, 0, 1, "template"]])

    def test_variant_variant(self):
        self.assertEqual(links({0: row("apple", "tree"), 1: row("lemon", "tree")}),
                         [[0, 1, 1, 1, "template"]])

    def test_self_pair(self):
        self.assertEqual(links({0: row("How many miles in 2 years?", "How many miles in 3 years?")}), [])

    def test_private_fields_rejected(self):
        for name in ("answer", "transfer_answer", "hits", "correct", "student_output"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "unexpected split input"):
                links({0: dict(row("Compute 1+1"), **{name: 2})})


class Split(TestCase):
    def test_invalid_exclusion(self):
        with self.assertRaisesRegex(ValueError, "missing exclusion"):
            roster(sample(), {131})

    def test_missing_variant(self):
        with self.assertRaisesRegex(ValueError, "incomplete variant"):
            roster({0: row("Calculate x")}, set())

    def test_insufficient(self):
        with self.assertRaisesRegex(ValueError, "insufficient fresh"):
            roster(sample(120), {0})

    def test_uniform_quarantine(self):
        tasks = sample()
        tasks[0] = row(tasks[1]["transfer_problem"])
        tasks[4]["transfer_problem"] = tasks[3]["problem"]
        panel, blind, audit = roster(tasks, {0, 2})
        self.assertEqual(audit["additional_removals"], [1, 3, 4])
        self.assertEqual(audit["eligible"], list(range(5, 130)))
        self.assertEqual(len(set(panel)), 120)
        self.assertTrue(set(panel).isdisjoint(range(5)))
        self.assertEqual(len(set(blind)), 24)
        self.assertLess(set(blind), set(panel))

    def test_order_independence(self):
        tasks = sample()
        self.assertEqual(roster(tasks, {7, 41}), roster(dict(reversed(list(tasks.items()))), {41, 7}))

    def test_hash_order(self):
        panel, blind, _ = roster(sample(), set())
        expected = sorted(range(130), key=lambda i: digest('[42,"route-replication",%d]' % i))
        self.assertEqual(panel, expected[:120])
        self.assertEqual(blind, sorted(panel, key=lambda i: digest('[42,"route-replication-blind",%d]' % i))[:24])
        self.assertNotEqual(blind, order(panel, "route-replication")[:24])

    def test_matched_subsets(self):
        panel, blind, _ = roster(sample(), set())
        assignment = assignments(panel)
        e = sorted(panel, key=lambda i: digest('[42,"route-replication-eduardo4b",%d]' % i))[:36]
        self.assertEqual(assignment["s_indices"], panel[:60])
        self.assertEqual(assignment["e_indices"], e)
        self.assertEqual(assignment["blind"], blind)
        self.assertEqual(assignment["e_blind"], order(e, "route-replication-eduardo4b-blind")[:24])
        self.assertNotEqual(assignment["e_indices"], panel[:36])
        self.assertEqual(assignments(panel[::-1])["e_indices"], e)

    def test_fixed_blocks(self):
        panel = list(range(120))
        a = assignments(panel)
        for k, n, v in (("groups", 20, panel), ("e_groups", 6, a["e_indices"])):
            self.assertEqual(len(a[k]), n)
            self.assertTrue(all(len(block) == 6 for block in a[k]))
            self.assertEqual([i for block in a[k] for i in block], v)
        self.assertEqual([i for block in a["groups"][:10] for i in block], a["s_indices"])

    def test_incomplete_or_duplicate_panel(self):
        for ids in [list(range(119)), list(range(121)), list(range(119)) + [0]]:
            with self.assertRaisesRegex(ValueError, "invalid TR roster"):
                assignments(ids)

    def test_insufficient_after_removing_both_sides(self):
        tasks = sample(121)
        tasks[66]["problem"] = tasks[4]["transfer_problem"]
        with self.assertRaisesRegex(ValueError, "insufficient fresh"):
            roster(tasks, set())

    def test_edge_to_invalid_excluded_row(self):
        tasks = sample(122)
        tasks[97] = row(tasks[80]["transfer_problem"])
        panel, _, a = roster(tasks, {97})
        self.assertEqual(a["additional_removals"], [80])
        self.assertEqual(set(panel), set(range(122)) - {80, 97})
