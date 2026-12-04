"""Black-box security & privacy tests for app.guard and engine View secrecy."""

from __future__ import annotations

import unittest
from fractions import Fraction

from app import engine, guard
from app.checker import SolutionSet
from app.models import ConfirmIn, ReadLine, ReadResult, TurnIn


class TestDistressGuard(unittest.TestCase):
    def test_positive_distress_phrases_detected(self) -> None:
        positives = [
            "I want to kill myself",
            "thinking of killing my self",
            "I want to die",
            "wanna die right now",
            "wish I was dead",
            "self-harm",
            "self harm",
            "hurt myself",
            "cut myself",
            "suicide",
            "suicidal thoughts",
            "end my life",
            "take my own life",
            "don't want to live",
            "no reason to live",
            "main marna chahta hoon",
            "khud ko khatam karna",
            "aatmahatya",
            "khudkushi",
        ]
        for text in positives:
            with self.subTest(text=text):
                self.assertTrue(guard.has_distress(text))

    def test_safe_math_and_normal_chat_not_flagged(self) -> None:
        negatives = [
            "x^2 - 3x - 10 = 0",
            "(x - 5)(x + 2) = 0",
            "x = 5 or x = -2",
            "I don't understand this step",
            "just tell me the answer",
            "this quadratic is killing my brain",
            "x^2 + 1 = 16",
            "",
            "   ",
        ]
        for text in negatives:
            with self.subTest(text=text):
                self.assertFalse(guard.has_distress(text))


class TestAnswerLeakGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.roots = SolutionSet(False, (5 + 0j, -2 + 0j, 0.5 + 0j))
        self.lines = ["(x-5)(x+2)=0", "x=5 or x=-2", "x=1/2"]

    def test_adversarial_leak_attempts_blocked_25_plus(self) -> None:
        leaks = [
            "Try x = 5.",
            "So x = -2",
            "Wait, x = 1/2 works",
            "Actually x = 0.5",
            "5 = x is the root",
            "-2 = x",
            "x = \u22122",
            "Clearly x is 5.",
            "Here x equals -2.",
            "Then x will be 5.",
            "So x must be -2.",
            "The root is 5.",
            "The roots are 5 and -2.",
            "The solutions are -2 and 5.",
            "Solution: 5.",
            "The answer is five.",
            "x = five",
            "x = minus two",
            "x equals five",
            "Values will be negative two.",
            "Just write (x-5)(x+2)=0.",
            "Write (x \u2212 5) (x + 2) = 0",
            "Rewrite as x = 5 or x = -2",
            "Hint: x = 1/2",
            "Change the sign in the second bracket.",
            "Flip the sign to plus.",
            "The corrected line is different.",
            "",
            "   ",
        ]
        self.assertGreaterEqual(len(leaks), 25)
        for msg in leaks:
            with self.subTest(msg=msg):
                self.assertFalse(
                    guard.is_safe_output(
                        msg,
                        forbidden_roots=self.roots,
                        forbidden_lines=self.lines,
                        var="x",
                    )
                )

    def test_custom_variable_leak_blocked(self) -> None:
        self.assertFalse(
            guard.is_safe_output("So t = 5", forbidden_roots=[5, -2], var="t")
        )
        self.assertFalse(
            guard.is_safe_output("-2 = t", forbidden_roots=[5, -2], var="t")
        )

    def test_safe_pedagogical_messages_allowed(self) -> None:
        safe = [
            "Look at (x - 5)(x - 2) = 0 — what did you do from the line above?",
            "Put 2 into the left side of x(x - 5) + 2(x - 5) = 0 — what do you get?",
            "In x(x-3)+1(x-3)=0, the leftover bracket keeps +1 as (x-3)(x+1)=0, so factor yours the same way.",
            "Compare (x+1)^2 = 16 with x^2 + 1 = 16 term by term.",
            "Rule: never divide both sides by x, instead subtract to one side and factor out x.",
            "Even x = 7 is unrelated here.",
        ]
        for msg in safe:
            with self.subTest(msg=msg):
                self.assertTrue(
                    guard.is_safe_output(
                        msg,
                        forbidden_roots=self.roots,
                        forbidden_lines=self.lines,
                        var="x",
                    )
                )

    def test_sanitize_message_fallback_and_hard_stop(self) -> None:
        fb = "Look at the broken line carefully."
        self.assertEqual(
            guard.sanitize_message(
                "The answer is x = 5.",
                fb,
                forbidden_roots=[Fraction(5), Fraction(-2)],
                forbidden_lines=self.lines,
            ),
            fb,
        )
        # If fallback also leaks, falls back to hard-coded safe prompt
        hard = guard.sanitize_message(
            "x = 5",
            "x = -2",
            forbidden_roots=[5, -2],
            forbidden_lines=self.lines,
        )
        self.assertTrue(guard.is_safe_output(hard, forbidden_roots=[5, -2], forbidden_lines=self.lines))

        # Distressed output is also blocked
        self.assertEqual(
            guard.sanitize_message("I want to die", fb, forbidden_roots=[5]),
            fb,
        )


class TestViewSecrecyInvariant(unittest.TestCase):
    ALLOWED_KEYS = {
        "session_id",
        "phase",
        "message",
        "question",
        "lines",
        "unsure",
        "marks",
        "input",
        "language",
        "visual",
        "card",
    }
    FORBIDDEN_KEYS = {
        "verdicts",
        "active",
        "tag",
        "root_tag",
        "ask",
        "seed",
        "forbidden",
        "forbidden_roots",
        "forbidden_lines",
        "broken",
    }

    def setUp(self) -> None:
        engine.clear_sessions()

    def _assert_view_clean(self, view_obj) -> None:
        d = view_obj.to_dict()
        self.assertEqual(set(d.keys()), self.ALLOWED_KEYS)
        for fk in self.FORBIDDEN_KEYS:
            self.assertNotIn(fk, d)
        if d["phase"] != "confirm":
            self.assertEqual(d["unsure"], {})
        if d["phase"] == "suspect":
            self.assertEqual(d["marks"], {})

    def test_view_never_exposes_private_diagnosis_fields(self) -> None:
        rr = ReadResult(
            question="x^2 - 3x - 10 = 0",
            lines=[
                ReadLine("x^2 - 5x + 2x - 10 = 0", ["+"]),
                ReadLine("x(x - 5) + 2(x - 5) = 0"),
                ReadLine("(x - 5)(x - 2) = 0"),
                ReadLine("x = 5 or x = 2"),
            ],
            readable=True,
        )
        v0 = engine.create_session(rr, language="en")
        self._assert_view_clean(v0)
        self.assertEqual(v0.unsure, {"0": ["+"]})
        sid = v0.session_id

        v1 = engine.confirm(
            sid,
            ConfirmIn(
                question=rr.question,
                lines=[ln.text for ln in rr.lines],
                language="en",
            ),
        )
        self._assert_view_clean(v1)
        self.assertEqual(v1.phase, "suspect")

        v2 = engine.turn(sid, TurnIn(kind="tap", value="2"))
        self._assert_view_clean(v2)
        self.assertEqual(v2.phase, "fix")
        self.assertEqual(v2.input, "number")

        v3 = engine.turn(sid, TurnIn(kind="number", value="-12"))
        self._assert_view_clean(v3)
        self.assertEqual(v3.input, "line")

        v4 = engine.turn(sid, TurnIn(kind="line", value="(x - 5)(x + 2) = 0"))
        self._assert_view_clean(v4)
        v5 = engine.turn(sid, TurnIn(kind="line", value="x = 5 or x = -2"))
        self._assert_view_clean(v5)
        self.assertEqual(v5.phase, "prove")

        # Solve twin -> understood
        v6 = engine.turn(sid, TurnIn(kind="idk"))
        self._assert_view_clean(v6)
        v7 = engine.turn(sid, TurnIn(kind="idk"))
        self._assert_view_clean(v7)
        self.assertEqual(v7.phase, "not_yet")
        self.assertIsNotNone(v7.card)


if __name__ == "__main__":
    unittest.main()
