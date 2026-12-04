"""Black-box unit tests for app.mathparse (safe zero-eval algebra parser)."""

from __future__ import annotations

import unittest
from fractions import Fraction

from app.mathparse import (
    MAX_DEGREE,
    MAX_DIGITS,
    MAX_EXPONENT,
    MAX_LEN,
    MAX_NESTING,
    MAX_PLUS_MINUS,
    ParseError,
    detect_var,
    eval_complex,
    eval_const_fraction,
    eval_fraction,
    expr,
    line,
    parse_expr,
    parse_line,
)


class TestMathParseNormalizationAndOperators(unittest.TestCase):
    def test_unicode_operators_normalized(self) -> None:
        cases = [
            ("2x \u2212 3 = 5", 4),      # minus sign −
            ("2x \u2013 3 = 5", 4),      # en dash –
            ("2x \u2014 3 = 5", 4),      # em dash —
            ("3 \u00d7 x = 12", 4),      # ×
            ("3 \u00b7 x = 12", 4),      # ·
            ("x \u00f7 2 = 2", 4),       # ÷
            ("x\u00b2 = 16", 4),         # ²
            ("x\u00b3 = 64", 4),         # ³
            ("x**2 = 16", 4),            # **
        ]
        for text, x_val in cases:
            with self.subTest(text=text):
                branches = parse_line(text)
                self.assertEqual(len(branches), 1)
                lhs, rhs = branches[0]
                self.assertEqual(
                    eval_fraction(lhs, Fraction(x_val)),
                    eval_fraction(rhs, Fraction(x_val)),
                )

    def test_unicode_sqrt_and_keyword_sqrt(self) -> None:
        b1 = parse_line("x = \u221a16")
        b2 = parse_line("x = sqrt(16)")
        self.assertEqual(len(b1), 1)
        self.assertEqual(len(b2), 1)
        self.assertEqual(eval_const_fraction(b1[0][1]), Fraction(4))
        self.assertEqual(eval_const_fraction(b2[0][1]), Fraction(4))

        # Unicode √ attached to parenthesized expression
        b3 = parse_line("x = \u221a(13)")
        self.assertAlmostEqual(eval_complex(b3[0][1], 0j).real, 13**0.5, places=12)

    def test_implicit_multiplication(self) -> None:
        cases = [
            ("2x = 6", Fraction(3)),
            ("3(x - 1) = 6", Fraction(3)),
            ("(x - 5)(x + 2) = 0", Fraction(5)),
            ("x(x - 5) = 0", Fraction(5)),
            ("2(x + 1)(x - 3) = 0", Fraction(3)),
            ("(x + 1)2 = 8", Fraction(3)),
            ("2x^2 = 18", Fraction(3)),
        ]
        for text, root in cases:
            with self.subTest(text=text):
                lhs, rhs = parse_line(text)[0]
                self.assertEqual(eval_fraction(lhs, root), eval_fraction(rhs, root))

    def test_unary_minus_precedence_with_power(self) -> None:
        node = parse_expr("-x^2")
        # -x^2 means -(x^2), so at x = 3 it is -9, not +9
        self.assertEqual(eval_fraction(node, Fraction(3)), Fraction(-9))
        node2 = parse_expr("(-x)^2")
        self.assertEqual(eval_fraction(node2, Fraction(3)), Fraction(9))

    def test_aliases_expr_and_line(self) -> None:
        e = expr("2x + 1")
        self.assertEqual(eval_fraction(e, Fraction(2)), Fraction(5))
        b = line("2x + 1 = 5")
        self.assertEqual(len(b), 1)


class TestMathParseBranchingAndDecimals(unittest.TestCase):
    def test_plus_minus_single_and_double(self) -> None:
        b1 = parse_line("x = 1 \u00b1 2")
        self.assertEqual(len(b1), 2)
        vals1 = sorted(eval_const_fraction(rhs) for _, rhs in b1)
        self.assertEqual(vals1, [Fraction(-1), Fraction(3)])

        b2 = parse_line("x = 1 \u00b1 2 \u00b1 4")
        self.assertEqual(len(b2), 4)
        vals2 = sorted(eval_const_fraction(rhs) for _, rhs in b2)
        self.assertEqual(vals2, [Fraction(-5), Fraction(-1), Fraction(3), Fraction(7)])

    def test_plus_minus_cap_exceeded(self) -> None:
        too_many = "x = 1" + " \u00b1 2" * (MAX_PLUS_MINUS + 1)
        with self.assertRaises(ParseError):
            parse_line(too_many)

    def test_multi_part_separators_and_prev_lhs_reuse(self) -> None:
        b_or = parse_line("x = 5 or x = -2")
        self.assertEqual(len(b_or), 2)
        self.assertEqual(eval_const_fraction(b_or[0][1]), Fraction(5))
        self.assertEqual(eval_const_fraction(b_or[1][1]), Fraction(-2))

        b_comma = parse_line("x = 5, -2")
        self.assertEqual(len(b_comma), 2)
        self.assertEqual(eval_const_fraction(b_comma[0][1]), Fraction(5))
        self.assertEqual(eval_const_fraction(b_comma[1][1]), Fraction(-2))

        b_semi = parse_line("x = 5; x = -2")
        self.assertEqual(len(b_semi), 2)

        prev_lhs = parse_expr("x")
        b_bare = parse_line("-2", prev_lhs=prev_lhs)
        self.assertEqual(len(b_bare), 1)
        self.assertEqual(eval_const_fraction(b_bare[0][1]), Fraction(-2))

    def test_exact_fraction_decimals(self) -> None:
        node = parse_expr("0.1 + 0.2")
        self.assertEqual(eval_const_fraction(node), Fraction(3, 10))
        self.assertEqual(eval_const_fraction(parse_expr("1.25")), Fraction(5, 4))
        self.assertEqual(eval_const_fraction(parse_expr(".5")), Fraction(1, 2))
        self.assertEqual(eval_const_fraction(parse_expr("0.123456")), Fraction(123456, 1000000))

    def test_detect_var(self) -> None:
        self.assertEqual(detect_var("t^2 - 5t + 6 = 0"), "t")
        self.assertEqual(detect_var("m = 3 or m = -2"), "m")
        self.assertEqual(detect_var("z = (1 + sqrt(5))/2"), "z")
        self.assertEqual(detect_var("2 + 3 = 5"), "x")
        self.assertEqual(detect_var("x + y = 5"), "x")


class TestMathParseHostileAndBoundaryInputs(unittest.TestCase):
    def test_code_injection_and_unknown_identifiers_rejected(self) -> None:
        hostile = [
            "__import__('os').system('id') = 0",
            "eval('1+1') = 2",
            "exec('x=1') = 0",
            "open('foo') = 0",
            "getattr(x, '__class__') = 0",
            "y + 1 = 0",
            "pi * x = 1",
            "sin(x) = 0",
            "cos(0) = 1",
            "lambda x: x",
        ]
        for text in hostile:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_line(text)

    def test_exponent_caps_and_invalid_exponents(self) -> None:
        # Allowed up to MAX_EXPONENT (4)
        self.assertEqual(len(parse_line(f"x^{MAX_EXPONENT} = 16")), 1)
        self.assertEqual(len(parse_line("x^0 = 1")), 1)

        bad_exps = [
            f"x^{MAX_EXPONENT + 1} = 0",
            "x^99 = 1",
            "x^-1 = 1",
            "x^1.5 = 1",
            "x^x = 1",
            "2^2^2 = 8",
            "x^ = 1",
        ]
        for text in bad_exps:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_line(text)

    def test_digit_count_cap(self) -> None:
        ok_digits = "1" * MAX_DIGITS
        self.assertEqual(eval_const_fraction(parse_expr(ok_digits)), Fraction(int(ok_digits)))

        too_many_int = "1" * (MAX_DIGITS + 1)
        with self.assertRaises(ParseError):
            parse_line(f"x = {too_many_int}")

        too_many_dec = "0." + "1" * MAX_DIGITS  # 1 + 7 = 8 digits
        with self.assertRaises(ParseError):
            parse_line(f"x = {too_many_dec}")

    def test_degree_cap_including_intermediate_overflow(self) -> None:
        # Degree 6 is allowed
        self.assertEqual(len(parse_line(f"x^{MAX_DEGREE - 2} * x^2 = 1")), 1)
        self.assertEqual(len(parse_line("(x^3)^2 = 64")), 1)

        over_deg = [
            "x^4 * x^3 = 0",
            "(x^4)^4 = 0",          # intermediate exponentiation overflow
            "(x^2)^4 = 0",
            "(x^3 * x^3) * x = 0",
            "x*x*x*x*x*x*x = 0",
            "(x+1)(x+2)(x+3)(x+4)(x+5)(x+6)(x+7) = 0",
        ]
        for text in over_deg:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_line(text)

    def test_nesting_depth_cap(self) -> None:
        # Unary operators increase nesting depth inside MAX_LEN=120
        within = "-" * (MAX_NESTING - 2) + "x"
        self.assertIsNotNone(parse_expr(within))

        too_deep_unary = "-" * (MAX_NESTING + 1) + "x = 0"
        self.assertLessEqual(len(too_deep_unary), MAX_LEN)
        with self.assertRaises(ParseError):
            parse_line(too_deep_unary)

        # 59 nested parens around -x has len 120 and exceeds MAX_NESTING=60
        too_deep_parens = "(" * 59 + "-x" + ")" * 59
        self.assertEqual(len(too_deep_parens), MAX_LEN)
        with self.assertRaises(ParseError):
            parse_expr(too_deep_parens)

    def test_length_cap(self) -> None:
        exact_120 = "x+" + "1+" * 57 + "1=10"
        exact_120 = exact_120[:MAX_LEN - 3] + "=10"
        if len(exact_120) != MAX_LEN:
            exact_120 = "x" + " " * (MAX_LEN - 4) + "= 0"
        self.assertEqual(len(exact_120), MAX_LEN)
        self.assertEqual(len(parse_line(exact_120)), 1)

        too_long = "x" + " " * (MAX_LEN - 3) + "= 0"
        self.assertEqual(len(too_long), MAX_LEN + 1)
        with self.assertRaises(ParseError):
            parse_line(too_long)

    def test_sqrt_of_variable_and_division_by_zero_rejected(self) -> None:
        for text in [
            "sqrt(x) = 2",
            "\u221ax = 3",
            "sqrt(x + 1) = 4",
            "x / 0 = 1",
            "x / (2 - 2) = 1",
            "x / (sqrt(4) - 2) = 1",
        ]:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_line(text)

    def test_malformed_syntax_rejected_cleanly(self) -> None:
        malformed = [
            "",
            "   ",
            "x + 1",
            "x = 1 = 2",
            "= 5",
            "x =",
            "(x + 1 = 0",
            "x + 1) = 0",
            "1..2 = x",
            "1. = x",
            ". = x",
            "x = 5 or",
            "or x = 5",
            "x = 5 $",
            "x = @",
        ]
        for text in malformed:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_line(text)

    def test_parse_expr_rejects_equations_and_separators(self) -> None:
        for text in ["x = 1", "1, 2", "1 or 2", "1 \u00b1 2"]:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_expr(text)


if __name__ == "__main__":
    unittest.main()
