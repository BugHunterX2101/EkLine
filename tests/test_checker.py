"""Black-box unit tests for app.checker, app.tagger, and app.twins."""

from __future__ import annotations

import cmath
import random
import re
import unittest
from fractions import Fraction

from app import checker, tagger, twins
from app.mathparse import ParseError, parse_line


class TestSolset(unittest.TestCase):
    def test_complex_roots_distinguished_over_C(self) -> None:
        s1 = checker.solset("x^2 + 1 = 0")
        s2 = checker.solset("x^2 + 4 = 0")
        s3 = checker.solset("x^2 + 2x + 5 = 0")

        self.assertFalse(s1.is_all)
        self.assertEqual(len(s1.roots), 2)
        self.assertNotEqual(s1, s2)
        self.assertTrue(checker.same_solset(s1, checker.SolutionSet(False, (-1j, 1j))))
        self.assertTrue(checker.same_solset(s2, checker.SolutionSet(False, (-2j, 2j))))
        self.assertTrue(checker.same_solset(s3, checker.SolutionSet(False, (-1 - 2j, -1 + 2j))))

    def test_uncancelled_denominator_exclusion(self) -> None:
        s1 = checker.solset("(x^2 - 4)/(x - 2) = 0")
        self.assertFalse(s1.is_all)
        self.assertEqual(len(s1.roots), 1)
        self.assertAlmostEqual(s1.roots[0].real, -2.0, places=9)
        self.assertAlmostEqual(s1.roots[0].imag, 0.0, places=9)

        s2 = checker.solset("(x^2 - 1)/(x - 1) = 0")
        self.assertEqual(len(s2.roots), 1)
        self.assertAlmostEqual(s2.roots[0].real, -1.0, places=9)

        s3 = checker.solset("x/(x - 1) = 1/(x - 1)")
        self.assertFalse(s3.is_all)
        self.assertEqual(s3.roots, ())

        s4 = checker.solset("1/(x - 3) = 0")
        self.assertFalse(s4.is_all)
        self.assertEqual(s4.roots, ())

    def test_identities_and_contradictions(self) -> None:
        s_all = checker.solset("0 = 0")
        self.assertTrue(s_all.is_all)
        self.assertEqual(s_all.roots, ())

        s_id = checker.solset("2(x + 1) - 2x - 2 = 0")
        self.assertTrue(s_id.is_all)

        s_empty = checker.solset("0 = 1")
        self.assertFalse(s_empty.is_all)
        self.assertEqual(s_empty.roots, ())

        self.assertNotEqual(s_all, s_empty)

    def test_surd_roots(self) -> None:
        s_quad = checker.solset("x^2 - 3x - 1 = 0")
        s_surd = checker.solset("x = (3 \u00b1 sqrt(13))/2")
        self.assertEqual(s_quad, s_surd)

        s_sq = checker.solset("(x - 1)^2 = 5")
        s_sq_sol = checker.solset("x = 1 \u00b1 \u221a5")
        self.assertEqual(s_sq, s_sq_sol)

        s_lin = checker.solset("\u221a2 * x = \u221a8")
        self.assertTrue(checker.same_solset(s_lin, checker.solset("x = 2")))

        s_conj = checker.solset("(1 + sqrt(2))x = 3 + 2sqrt(2)")
        self.assertTrue(
            checker.same_solset(s_conj, checker.SolutionSet(False, (complex(1 + 2**0.5),)))
        )

    def test_degree_3_to_6_polynomials(self) -> None:
        # Degree 3 with rational roots
        d3 = checker.solset("(x - 1)(x - 2)(x + 3) = 0")
        self.assertTrue(checker.same_solset(d3, checker.solset("x^3 - 7x + 6 = 0")))

        # Degree 3 with complex roots: x^3 - 2 = 0
        d3c = checker.solset("x^3 - 2 = 0")
        r = 2.0 ** (1.0 / 3.0)
        expected_d3c = checker.SolutionSet(
            False,
            tuple(r * cmath.exp(2j * cmath.pi * k / 3) for k in range(3)),
        )
        self.assertTrue(checker.same_solset(d3c, expected_d3c, tol=1e-7))

        # Degree 4: x^4 - 1 = 0
        d4 = checker.solset("x^4 - 1 = 0")
        self.assertTrue(
            checker.same_solset(d4, checker.SolutionSet(False, (1 + 0j, -1 + 0j, 1j, -1j)))
        )

        # Degree 5: x^4 * x - x = 0 (respecting MAX_EXPONENT=4)
        d5 = checker.solset("x^4 * x - x = 0")
        self.assertTrue(
            checker.same_solset(d5, checker.SolutionSet(False, (0j, 1 + 0j, -1 + 0j, 1j, -1j)))
        )

        # Degree 6: (x^3)^2 - 1 = 0 (respecting MAX_EXPONENT=4)
        d6 = checker.solset("(x^3)^2 - 1 = 0")
        expected_d6 = checker.SolutionSet(
            False,
            tuple(cmath.exp(2j * cmath.pi * k / 6) for k in range(6)),
        )
        self.assertTrue(checker.same_solset(d6, expected_d6, tol=1e-7))

        # Degree 6 with non-rational roots (Durand-Kerner): x^4 * x^2 - 2 = 0
        d6_irr = checker.solset("x^4 * x^2 - 2 = 0")
        r6 = 2.0 ** (1.0 / 6.0)
        expected_d6_irr = checker.SolutionSet(
            False,
            tuple(r6 * cmath.exp(2j * cmath.pi * k / 6) for k in range(6)),
        )
        self.assertTrue(checker.same_solset(d6_irr, expected_d6_irr, tol=1e-7))

        # Degree 6 with mixed real & complex roots
        d6_mixed = checker.solset("(x^2 - 1)(x^2 - 4)(x^2 + 9) = 0")
        self.assertEqual(len(d6_mixed.roots), 6)
        self.assertTrue(
            checker.same_solset(
                d6_mixed,
                checker.SolutionSet(False, (-2 + 0j, -1 + 0j, 1 + 0j, 2 + 0j, -3j, 3j)),
            )
        )


class TestCheckStepAndChain(unittest.TestCase):
    def test_check_step_holds_rounded_broke(self) -> None:
        self.assertEqual(checker.check_step("x^2 - 3x - 10 = 0", "(x - 5)(x + 2) = 0"), "holds")
        self.assertEqual(checker.check_step("2x = 1", "x = 0.5"), "holds")

        # Within ROUND_TOL (0.006)
        self.assertEqual(checker.check_step("3x = 1", "x = 0.333"), "rounded")
        self.assertEqual(checker.check_step("x^2 = 2", "x = \u00b1 1.414"), "rounded")
        self.assertEqual(checker.check_step("x = 1", "x = 1.0059"), "rounded")

        # Beyond ROUND_TOL -> broke
        self.assertEqual(checker.check_step("x = 1", "x = 1.007"), "broke")
        self.assertEqual(checker.check_step("x^2 + 1 = 0", "x^2 + 4 = 0"), "broke")
        self.assertEqual(checker.check_step("0 = 0", "x = 1"), "broke")

    def test_check_chain_aarav_journey(self) -> None:
        res = checker.check_chain(
            "x^2 - 3x - 10 = 0",
            [
                "x^2 - 5x + 2x - 10 = 0",
                "x(x - 5) + 2(x - 5) = 0",
                "(x - 5)(x - 2) = 0",
                "x = 5 or x = 2",
            ],
        )
        self.assertEqual(res.verdicts, ["holds", "holds", "broke", "carried"])
        self.assertEqual(res.active, 2)
        self.assertEqual(res.var, "x")

    def test_check_chain_meena_journey(self) -> None:
        res = checker.check_chain(
            "(x + 1)^2 = 16",
            [
                "x^2 + 1 = 16",
                "x^2 = 15",
            ],
        )
        self.assertEqual(res.verdicts, ["broke", "carried"])
        self.assertEqual(res.active, 0)

    def test_check_chain_non_textbook_valid_methods_and_equivalent_forms(self) -> None:
        # Quadratic formula
        res_qf = checker.check_chain(
            "x^2 - 3x - 10 = 0",
            [
                "x = (3 \u00b1 \u221a49)/2",
                "x = 5 or x = -2",
            ],
        )
        self.assertEqual(res_qf.verdicts, ["holds", "holds"])
        self.assertIsNone(res_qf.active)

        # Completing the square
        res_cs = checker.check_chain(
            "x^2 - 3x - 10 = 0",
            [
                "(x - 1.5)^2 = 12.25",
                "x - 1.5 = \u00b1 3.5",
                "x = -2, 5",
            ],
        )
        self.assertEqual(res_cs.verdicts, ["holds", "holds", "holds"])
        self.assertIsNone(res_cs.active)

        # Equivalent factor order
        res_eq = checker.check_chain(
            "x^2 - 3x - 10 = 0",
            [
                "(x + 2)(x - 5) = 0",
                "(x - 5)(x + 2) = 0",
                "x = -2 or x = 5",
            ],
        )
        self.assertEqual(res_eq.verdicts, ["holds", "holds", "holds"])
        self.assertIsNone(res_eq.active)

    def test_check_chain_unparseable_line_is_unchecked(self) -> None:
        res = checker.check_chain(
            "2x + 1 = 5",
            ["2x = 4", "some garbage ???", "x = 2"],
        )
        self.assertEqual(res.verdicts, ["holds", "unchecked", "holds"])
        self.assertIsNone(res.active)


class TestSolvedFormAndGuessBarrier(unittest.TestCase):
    def test_is_solved_form(self) -> None:
        for ok in ["x = 5", "5 = x", "x = -2 or x = 5", "x = (3 \u00b1 sqrt(13))/2", "x = 1/2"]:
            with self.subTest(ok=ok):
                self.assertTrue(checker.is_solved_form(ok))

        for nope in ["2x = 10", "(x - 5)(x + 2) = 0", "x^2 = 4", "x + 1 = 5", "x = x", "bad"]:
            with self.subTest(nope=nope):
                self.assertFalse(checker.is_solved_form(nope))

    def test_is_guess_barrier(self) -> None:
        # Refused bare guesses from unfactored quadratics
        self.assertTrue(checker.is_guess_barrier("x^2 - 3x - 10 = 0", "x = 5"))
        self.assertTrue(checker.is_guess_barrier("x^2 - 3x - 10 = 0", "x = 5 or x = -2"))
        self.assertTrue(checker.is_guess_barrier("x^2 + 2x - 8 = 0", "x = 2 or x = -4"))

        # Allowed transitions
        self.assertFalse(checker.is_guess_barrier("(x - 5)(x + 2) = 0", "x = 5 or x = -2"))
        self.assertFalse(checker.is_guess_barrier("(x - 1)^2 = 4", "x = 3 or x = -1"))
        self.assertFalse(checker.is_guess_barrier("2x + 1 = 9", "x = 4"))
        self.assertFalse(checker.is_guess_barrier("x = 5", "x = 5"))
        # Intermediate non-solved line is never blocked
        self.assertFalse(checker.is_guess_barrier("x^2 - 3x - 10 = 0", "(x - 5)(x + 2) = 0"))


class TestBreakTest(unittest.TestCase):
    def test_substitute_mode(self) -> None:
        probe = checker.break_test(
            prev_text="x(x - 5) + 2(x - 5) = 0",
            broken_text="(x - 5)(x - 2) = 0",
            question_text="x^2 - 3x - 10 = 0",
        )
        self.assertIsNotNone(probe)
        assert probe is not None
        self.assertEqual(probe.mode, "substitute")
        self.assertEqual(probe.value, 2)
        self.assertEqual(probe.expected, Fraction(-12))
        self.assertEqual(checker.eval_lhs(probe.prev_line, 2), Fraction(-12))
        self.assertTrue(checker.same_number("-12", probe.expected))

    def test_find_another_mode_never_reveals_lost_root(self) -> None:
        probe = checker.break_test(
            prev_text="x^2 = 9",
            broken_text="x = 3",
            question_text="x^2 = 9",
        )
        self.assertIsNotNone(probe)
        assert probe is not None
        self.assertEqual(probe.mode, "find_another")
        self.assertIsNone(probe.value)
        self.assertIsNone(probe.expected)

        probe_div = checker.break_test(
            prev_text="x^2 = 5x",
            broken_text="x = 5",
            question_text="x^2 = 5x",
        )
        self.assertIsNotNone(probe_div)
        assert probe_div is not None
        self.assertEqual(probe_div.mode, "find_another")
        self.assertIsNone(probe_div.value)

    def test_compare_mode_evaluates_lhs(self) -> None:
        # When allow_find_another=False (e.g. square_over_sum compare scaffold)
        probe = checker.break_test(
            prev_text="(x + 1)^2 = 16",
            broken_text="x^2 + 1 = 16",
            question_text="(x + 1)^2 = 16",
            allow_find_another=False,
        )
        self.assertIsNotNone(probe)
        assert probe is not None
        self.assertEqual(probe.mode, "compare")
        self.assertIsNotNone(probe.value)
        assert probe.value is not None
        q_roots = checker.solset("(x + 1)^2 = 16").roots
        b_roots = checker.solset("x^2 + 1 = 16").roots
        self.assertFalse(any(abs(complex(probe.value) - r) < 1e-7 for r in q_roots))
        self.assertFalse(any(abs(complex(probe.value) - r) < 1e-7 for r in b_roots))
        self.assertEqual(probe.expected, checker.eval_lhs("(x + 1)^2 = 16", probe.value))

        # When allow_find_another=True, no roots lost, and only non-integer root gained
        probe_default = checker.break_test(
            prev_text="x - 1 = 0",
            broken_text="(x - 1)(2x - 3) = 0",
            question_text="x - 1 = 0",
        )
        self.assertIsNotNone(probe_default)
        assert probe_default is not None
        self.assertEqual(probe_default.mode, "compare")
        self.assertNotIn(probe_default.value, (1,))
        self.assertEqual(probe_default.expected, checker.eval_lhs("x - 1 = 0", probe_default.value))

    def test_parse_probe_number_safety(self) -> None:
        self.assertEqual(checker.parse_probe_number("-12"), Fraction(-12))
        self.assertEqual(checker.parse_probe_number("3/4"), Fraction(3, 4))
        self.assertEqual(checker.parse_probe_number("0.25"), Fraction(1, 4))
        self.assertTrue(checker.same_number("0.5", Fraction(1, 2)))
        with self.assertRaises(ParseError):
            checker.parse_probe_number("x + 1")
        with self.assertRaises(ParseError):
            checker.parse_probe_number("__import__('os')")


class TestTagger(unittest.TestCase):
    def test_all_five_tags(self) -> None:
        self.assertEqual(tagger.tag("(x + 1)^2 = 16", "x^2 + 1 = 16"), "square_over_sum")
        self.assertEqual(tagger.tag("(x - 3)^2 = 25", "x^2 + 9 = 25"), "square_over_sum")

        self.assertEqual(tagger.tag("x^2 = 5x", "x = 5"), "divided_by_variable")
        self.assertEqual(tagger.tag("x(x - 4) = 0", "x - 4 = 0"), "divided_by_variable")

        self.assertEqual(
            tagger.tag("x(x - 5) + 2(x - 5) = 0", "(x - 5)(x - 2) = 0"),
            "factor_sign",
        )
        self.assertEqual(
            tagger.tag("x^2 - 3x - 10 = 0", "(x + 5)(x - 2) = 0"),
            "factor_sign",
        )

        self.assertEqual(tagger.tag("x^2 = 16", "x = 4"), "lost_plus_minus")
        self.assertEqual(tagger.tag("(x - 2)^2 = 9", "x - 2 = 3"), "lost_plus_minus")

        self.assertEqual(tagger.tag("x^2 = 16", "x^2 - 16 = 0"), "none")
        self.assertEqual(tagger.tag("x + 2 = 5", "x = 4"), "none")
        self.assertEqual(tagger.tag("0 = 0", "x = 1"), "none")
        self.assertEqual(tagger.tag("x + 2 = 5", "bad ???"), "none")


class TestTwins(unittest.TestCase):
    def test_twins_make_300_per_tag_verified(self) -> None:
        tags = [
            "square_over_sum",
            "divided_by_variable",
            "factor_sign",
            "lost_plus_minus",
            "none",
        ]
        avoid_map = {
            "square_over_sum": "(x + 1)^2 = 16",
            "divided_by_variable": "x^2 = 5x",
            "factor_sign": "x^2 - 3x - 10 = 0",
            "lost_plus_minus": "x^2 = 16",
            "none": "x^2 - 5x + 6 = 0",
        }
        rng = random.Random(42)
        for tag in tags:
            avoid_str = avoid_map[tag]
            avoid_sol = checker.solset(avoid_str)
            with self.subTest(tag=tag):
                for _ in range(300):
                    eq = twins.make(tag, rng=rng, avoid_roots=avoid_str)
                    self.assertNotIn("+ -", eq)
                    self.assertNotIn("+-", eq)
                    self.assertNotIn("--", eq)
                    self.assertNotIn("-+", eq)
                    self.assertIsNone(re.search(r"(?<!\d)1x\b", eq))

                    branches = parse_line(eq)
                    s = checker.solset(branches)
                    self.assertFalse(s.is_all)
                    self.assertEqual(len(s.roots), 2)
                    for r in s.roots:
                        self.assertAlmostEqual(r.imag, 0.0, places=9)
                        self.assertAlmostEqual(r.real, round(r.real), places=9)
                    self.assertFalse(checker.same_solset(s, avoid_sol))

    def test_twins_deterministic_seed_and_custom_var(self) -> None:
        eq1 = twins.make("factor_sign", rng=123, avoid_roots="t^2 - 3t - 10 = 0", var="t")
        eq2 = twins.make("factor_sign", rng=123, avoid_roots="t^2 - 3t - 10 = 0", var="t")
        self.assertEqual(eq1, eq2)
        self.assertIn("t", eq1)
        s = checker.solset(eq1, var="t")
        self.assertEqual(len(s.roots), 2)


if __name__ == "__main__":
    unittest.main()
