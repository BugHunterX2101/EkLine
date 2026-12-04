"""Black-box unit tests for app.coach (pure coaching finite state machine)."""

from __future__ import annotations

import random
import unittest

from app.coach import MAX_LEVEL, MAX_TURNS, MAX_TWINS, CoachState, allowance, step


class TestCoachAllowanceAndBasics(unittest.TestCase):
    def test_allowance_by_level(self) -> None:
        for lvl in (0, 1, 2, 3):
            self.assertEqual(allowance(lvl), 1)
        for lvl in (4, 5):
            self.assertEqual(allowance(lvl), 2)

    def test_step_does_not_mutate_input_state(self) -> None:
        s0 = CoachState(phase="suspect", level=0, tries=0, turns=0, twins=0)
        s1 = step(s0, "pick_right")
        self.assertEqual(s0.phase, "suspect")
        self.assertEqual(s0.turns, 0)
        self.assertEqual(s1.phase, "fix")
        self.assertEqual(s1.turns, 1)

    def test_unknown_event_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            step(CoachState(), "invalid_event")


class TestCoachTransitions(unittest.TestCase):
    def test_suspect_to_fix_transitions(self) -> None:
        s = CoachState(phase="suspect")
        r = step(s, "pick_right")
        self.assertEqual((r.phase, r.level, r.tries, r.turns), ("fix", 0, 0, 1))

        w = step(s, "pick_wrong")
        self.assertEqual((w.phase, w.level, w.tries, w.turns), ("fix", 1, 0, 1))

        b = step(s, "bad")
        self.assertEqual((b.phase, b.level, b.tries, b.turns), ("fix", 1, 0, 1))

    def test_probe_ok_and_ok_line_and_ok_done(self) -> None:
        s = CoachState(phase="fix", level=2, tries=1, turns=3)
        p = step(s, "probe_ok")
        self.assertEqual((p.phase, p.level, p.tries, p.turns), ("fix", 2, 0, 4))

        # ok_line in fix steps down level by 1 (clamped at 0)
        ok1 = step(p, "ok_line")
        self.assertEqual((ok1.phase, ok1.level, ok1.tries, ok1.turns), ("fix", 1, 0, 5))
        ok0 = step(CoachState(phase="fix", level=0, tries=0, turns=1), "ok_line")
        self.assertEqual(ok0.level, 0)

        # ok_done in fix transitions to prove at level 0
        pr = step(ok1, "ok_done")
        self.assertEqual((pr.phase, pr.level, pr.tries, pr.turns), ("prove", 0, 0, 6))

        # ok_line in prove keeps phase=prove
        pr2 = step(pr, "ok_line")
        self.assertEqual((pr2.phase, pr2.level, pr2.tries, pr2.turns), ("prove", 0, 0, 7))

        # ok_done in prove transitions to understood
        done = step(pr2, "ok_done")
        self.assertEqual((done.phase, done.tries, done.turns), ("understood", 0, 8))

    def test_bad_allowances_across_levels_0_to_5(self) -> None:
        s = CoachState(phase="fix", level=0, tries=0, turns=0)
        # Levels 0 -> 1 -> 2 -> 3 -> 4 each take 1 bad
        for expected_lvl in (1, 2, 3, 4):
            s = step(s, "bad")
            self.assertEqual(s.phase, "fix")
            self.assertEqual(s.level, expected_lvl)
            self.assertEqual(s.tries, 0)

        # Level 4 takes 2 bad replies
        s = step(s, "bad")
        self.assertEqual((s.phase, s.level, s.tries), ("fix", 4, 1))
        s = step(s, "bad")
        self.assertEqual((s.phase, s.level, s.tries), ("fix", 5, 0))

        # Level 5 takes 2 bad replies before not_yet
        s = step(s, "bad")
        self.assertEqual((s.phase, s.level, s.tries), ("fix", 5, 1))
        s = step(s, "bad")
        self.assertEqual(s.phase, "not_yet")
        self.assertGreater(s.level, MAX_LEVEL)

    def test_idk_and_ask_answer_in_fix_and_prove(self) -> None:
        # In fix, idk and ask_answer climb 1 level each regardless of allowance
        s = CoachState(phase="fix", level=4, tries=0, turns=0)
        s = step(s, "idk")
        self.assertEqual((s.phase, s.level), ("fix", 5))
        s = step(s, "ask_answer")
        self.assertEqual(s.phase, "not_yet")

        # In prove, idk and ask_answer act like twin_fail
        p = CoachState(phase="prove", level=0, tries=0, turns=5, twins=0)
        p1 = step(p, "idk")
        self.assertEqual((p1.phase, p1.twins), ("prove", 1))
        p2 = step(p1, "ask_answer")
        self.assertEqual((p2.phase, p2.twins), ("not_yet", MAX_TWINS))

    def test_twin_ok_and_twin_fail(self) -> None:
        p = CoachState(phase="prove", turns=4, twins=0)
        u = step(p, "twin_ok")
        self.assertEqual(u.phase, "understood")

        f1 = step(p, "twin_fail")
        self.assertEqual((f1.phase, f1.twins, f1.level), ("prove", 1, 0))
        f2 = step(f1, "twin_fail")
        self.assertEqual((f2.phase, f2.twins), ("not_yet", 2))

    def test_turn_cap_24_and_terminal_idempotency(self) -> None:
        # Non-understood reaching turn 24 -> not_yet
        s = CoachState(phase="fix", level=1, tries=0, turns=MAX_TURNS - 1)
        s24 = step(s, "ok_line")
        self.assertEqual(s24.turns, MAX_TURNS)
        self.assertEqual(s24.phase, "not_yet")

        # Already at turns == 24 -> stays not_yet without incrementing turns
        s25 = step(s24, "ok_done")
        self.assertEqual(s25.phase, "not_yet")
        self.assertEqual(s25.turns, MAX_TURNS)

        # Winning on turn 24 still reaches understood
        p = CoachState(phase="prove", turns=MAX_TURNS - 1)
        win = step(p, "twin_ok")
        self.assertEqual((win.phase, win.turns), ("understood", MAX_TURNS))

        # Terminal phases stay frozen
        stay_u = step(win, "bad")
        self.assertEqual(stay_u, win)

    def test_finite_termination_under_random_events(self) -> None:
        rng = random.Random(99)
        events = ("pick_right", "pick_wrong", "probe_ok", "ok_line", "bad", "idk", "ask_answer", "twin_fail")
        for _ in range(200):
            s = CoachState(phase="suspect")
            steps = 0
            while s.phase not in ("understood", "not_yet"):
                ev = rng.choice(events)
                s = step(s, ev)
                steps += 1
                self.assertLessEqual(steps, MAX_TURNS + 1)
            self.assertLessEqual(s.turns, MAX_TURNS)


if __name__ == "__main__":
    unittest.main()
