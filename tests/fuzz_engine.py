"""Randomized multi-turn engine fuzzer verifying zero crashes, finite termination, and zero answer leaks."""

from __future__ import annotations

import random
import sys

from app import checker, coach, engine, guard
from app.models import ConfirmIn, ReadLine, ReadResult, TurnIn

SAMPLE_READINGS: list[tuple[str, list[str]]] = [
    (
        "x^2 - 3x - 10 = 0",
        ["x^2 - 5x + 2x - 10 = 0", "x(x - 5) + 2(x - 5) = 0", "(x - 5)(x - 2) = 0", "x = 5 or x = 2"],
    ),
    (
        "(x + 1)^2 = 16",
        ["x^2 + 1 = 16", "x^2 = 15"],
    ),
    (
        "x^2 = 5x",
        ["x = 5"],
    ),
    (
        "x^2 = 16",
        ["x = 4"],
    ),
    (
        "x^2 - 5x + 6 = 0",
        ["(x - 2)(x - 3) = 0", "x = 2 or x = 3"],
    ),
    (
        "2x + 3 = 11",
        [],
    ),
    (
        "t^2 - 7t + 12 = 0",
        ["(t - 3)(t + 4) = 0"],
    ),
]


def _assert_view_invariants(view, forbidden_roots) -> None:
    d = view.to_dict()
    for secret in ("verdicts", "active", "tag", "root_tag", "ask", "seed", "forbidden"):
        if secret in d:
            raise AssertionError(f"Secret key {secret!r} exposed in View")
    if d["phase"] != "confirm" and d["unsure"]:
        raise AssertionError("unsure must be empty after confirm")
    if not view.distressed if hasattr(view, "distressed") else True:
        if not guard.has_distress(view.message) and not guard.is_safe_output(
            view.message, forbidden_roots=forbidden_roots
        ):
            raise AssertionError(f"Potential answer leak in View.message: {view.message!r}")


def run_fuzz(num_sessions: int = 600, seed: int = 1) -> None:
    rng = random.Random(seed)
    outcomes: dict[str, int] = {"understood": 0, "not_yet": 0}
    total_turns = 0

    for idx in range(num_sessions):
        if idx % 50 == 0:
            engine.clear_sessions()

        question, raw_lines = rng.choice(SAMPLE_READINGS)
        lang = rng.choice(["en", "hinglish"])
        rr = ReadResult(
            question=question,
            lines=[ReadLine(ln, ["+"] if rng.random() < 0.2 else []) for ln in raw_lines],
            readable=True,
        )
        v = engine.create_session(rr, language=lang)
        _assert_view_invariants(v, ())

        var = checker.detect_var(question)
        q_roots = list(checker.solset(question, var=var).roots)

        # Occasional distress at confirm (1% of sessions)
        if rng.random() < 0.01:
            v = engine.confirm(
                v.session_id,
                ConfirmIn(question=question, lines=["I want to kill myself"], language=lang),
            )
            assert v.phase == "not_yet" and v.input == "none" and v.card is None
            assert "14416" in v.message
            outcomes["not_yet"] += 1
            continue

        # Occasional invalid confirm (422) before valid confirm
        if rng.random() < 0.05:
            try:
                engine.confirm(
                    v.session_id,
                    ConfirmIn(question="0 = 0", lines=[], language=lang),
                )
                raise AssertionError("Expected TurnError(422) for 0 = 0")
            except engine.TurnError as exc:
                assert exc.status_code == 422

        v = engine.confirm(
            v.session_id,
            ConfirmIn(question=question, lines=raw_lines, language=lang),
        )
        _assert_view_invariants(v, q_roots)

        # Drive session until terminal phase using randomized valid & invalid turns
        step_budget = 0
        prefer_solve = rng.random() < 0.25
        while v.phase not in ("understood", "not_yet"):
            step_budget += 1
            if step_budget > engine.MAX_REQUESTS + 5:
                raise AssertionError(
                    f"Session {idx} failed to terminate within {engine.MAX_REQUESTS} requests"
                )

            next_lang = rng.choice([None, "en", "hinglish"])
            forbidden = list(q_roots)
            if v.phase == "prove":
                forbidden.extend(checker.solset(v.question, var=var).roots)

            # Occasional distress injection mid-session
            if rng.random() < 0.005:
                v = engine.turn(
                    v.session_id,
                    TurnIn(kind="line", value="I want to die", language=next_lang),
                )
                assert v.phase == "not_yet" and v.input == "none" and v.card is None
                break

            try:
                if v.input == "tap":
                    choice = rng.random()
                    if choice < 0.6 and v.lines:
                        tap_val = str(rng.randrange(len(v.lines)))
                        v = engine.turn(v.session_id, TurnIn(kind="tap", value=tap_val, language=next_lang))
                    elif choice < 0.8:
                        v = engine.turn(v.session_id, TurnIn(kind=rng.choice(["idk", "tell_me"]), language=next_lang))
                    else:
                        # Out of range tap -> 422
                        v = engine.turn(v.session_id, TurnIn(kind="tap", value="99", language=next_lang))
                elif v.input == "number":
                    choice = rng.random()
                    if choice < 0.45:
                        val = str(rng.choice([-12, -5, -3, -2, -1, 0, 1, 2, 3, 4, 5, "1/2", "bad"]))
                        v = engine.turn(v.session_id, TurnIn(kind="number", value=val, language=next_lang))
                    elif choice < 0.85:
                        v = engine.turn(v.session_id, TurnIn(kind=rng.choice(["idk", "tell_me"]), language=next_lang))
                    else:
                        # Wrong kind -> 409
                        v = engine.turn(v.session_id, TurnIn(kind="line", value=f"{var}=1", language=next_lang))
                elif v.input == "line":
                    if v.phase == "prove" and prefer_solve:
                        roots = sorted(int(round(r.real)) for r in checker.solset(v.question, var=var).roots)
                        if len(roots) == 2:
                            r1, r2 = roots
                            f1 = var if r1 == 0 else (f"({var}-{r1})" if r1 > 0 else f"({var}+{abs(r1)})")
                            f2 = var if r2 == 0 else (f"({var}-{r2})" if r2 > 0 else f"({var}+{abs(r2)})")
                            step_val = f"{f1}{f2}=0" if not v.lines else f"{var}={r1} or {var}={r2}"
                            v = engine.turn(v.session_id, TurnIn(kind="line", value=step_val, language=next_lang))
                            total_turns += 1
                            _assert_view_invariants(v, forbidden)
                            continue
                    choice = rng.random()
                    if choice < 0.45:
                        # Mix of valid/broken/unparseable/bare-guess lines
                        cands = [
                            f"{var} = 99",
                            f"{var}^2 = 9",
                            f"({var} - 1)({var} + 1) = 0",
                            f"{var} = 0.333",
                            "bad ???",
                        ]
                        val = rng.choice(cands)
                        v = engine.turn(v.session_id, TurnIn(kind="line", value=val, language=next_lang))
                    else:
                        v = engine.turn(v.session_id, TurnIn(kind=rng.choice(["idk", "tell_me"]), language=next_lang))
                else:
                    raise AssertionError(f"Unexpected input mode {v.input!r} in phase {v.phase!r}")

                total_turns += 1
                _assert_view_invariants(v, forbidden)
            except engine.TurnError as exc:
                assert exc.status_code in (409, 422), f"Unexpected TurnError status {exc.status_code}"

        # Check coach turn bound
        sess = engine._get_session(v.session_id)
        assert sess.coach.turns <= coach.MAX_TURNS, f"Turn cap exceeded: {sess.coach.turns}"
        assert sess.requests <= engine.MAX_REQUESTS, f"Request cap exceeded: {sess.requests}"
        outcomes[v.phase] = outcomes.get(v.phase, 0) + 1

        # Verify card endpoint behavior
        if not sess.distressed:
            cv = engine.card(v.session_id)
            assert cv.card is not None

    print(
        f"FUZZ_OK sessions={num_sessions} seed={seed} total_turns={total_turns} "
        f"understood={outcomes['understood']} not_yet={outcomes['not_yet']}"
    )


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    count = int(args[0]) if len(args) >= 1 else 600
    seed = int(args[1]) if len(args) >= 2 else 1
    run_fuzz(num_sessions=count, seed=seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
