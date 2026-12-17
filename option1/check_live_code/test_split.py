"""Outcome-free split checks with synthetic stem/variant pairs only."""
from unittest import TestCase
from protocol import digest
from split_utils import form, links, near, order, roster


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
        self.assertEqual(len(set(blind)), 48)
        self.assertLess(set(blind), set(panel))

    def test_order_independence(self):
        tasks = sample()
        self.assertEqual(roster(tasks, {7, 41}), roster(dict(reversed(list(tasks.items()))), {41, 7}))

    def test_hash_order(self):
        panel, blind, _ = roster(sample(), set())
        self.assertEqual(panel, sorted(range(130), key=lambda i: digest('[42,"panel",%d]' % i))[:120])
        self.assertEqual(blind, sorted(panel, key=lambda i: digest('[42,"blind",%d]' % i))[:48])
        self.assertNotEqual(blind, order(panel, "panel")[:48])
