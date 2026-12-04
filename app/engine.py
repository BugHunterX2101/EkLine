"""Session store, per-session locking, and coaching turn engine for Ek Line."""

from __future__ import annotations

import random
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from app import coach, guard, mathparse, messages, tagger, twins
from app.checker import (
    BreakProbe,
    SolutionSet,
    _in_roots,
    break_test,
    check_chain,
    check_step,
    is_guess_barrier,
    is_solved_form,
    parse_probe_number,
    same_number,
    solset,
)
from app.coach import CoachState
from app.mathparse import Expr, ParseError, detect_var, parse_line
from app.models import (
    CardOut,
    ConfirmIn,
    InputMode,
    Language,
    Phase,
    ReadResult,
    TurnIn,
    View,
    VisualSpec,
)

SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 200
MAX_REQUESTS = 60


class TurnError(Exception):
    """Domain/HTTP error raised by engine operations."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass
class Session:
    id: str
    language: Language
    question: str = ""
    lines: list[str] = field(default_factory=list)
    unsure: dict[str, list[str]] = field(default_factory=dict)
    verdicts: list[str] = field(default_factory=list)
    active: int | None = None
    broken: str = ""
    var: str = "x"
    tag: str = "none"
    root_tag: str = "none"
    ask: BreakProbe | None = None
    used_probe_values: set[int] = field(default_factory=set)
    marks: dict[str, str] = field(default_factory=dict)
    twin: str = ""
    twin_lines: list[str] = field(default_factory=list)
    twin_marks: dict[str, str] = field(default_factory=dict)
    forbidden_roots: list[complex] = field(default_factory=list)
    forbidden_lines: list[str] = field(default_factory=list)
    message: str = ""
    visual: VisualSpec | None = None
    card: CardOut | None = None
    coach: CoachState = field(default_factory=CoachState)
    stage: str = "confirm"  # "confirm" | "coach" | "done"
    distressed: bool = False
    requests: int = 0
    picked_right: bool = False
    probed: bool = False
    probe_shown: bool = False
    fixed: bool = False
    solved_twin: bool = False
    all_correct: bool = False
    looked_back: bool = False
    seed: int = 0
    rng: random.Random = field(default_factory=random.Random)
    last_active: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)


_store_lock = threading.Lock()
_sessions: dict[str, Session] = {}


def clear_sessions() -> None:
    """Clear all in-memory sessions (useful for isolated tests)."""
    with _store_lock:
        _sessions.clear()


def active_session_count() -> int:
    """Purge expired sessions and return active session count."""
    now = time.monotonic()
    with _store_lock:
        _purge_expired_locked(now)
        return len(_sessions)


def _purge_expired_locked(now: float) -> None:
    expired = [
        sid
        for sid, sess in _sessions.items()
        if (now - sess.last_active) > SESSION_TTL_SECONDS
    ]
    for sid in expired:
        del _sessions[sid]


def _get_session(session_id: str) -> Session:
    if not isinstance(session_id, str) or not session_id:
        raise TurnError(404, "Session expired. Start again.")
    now = time.monotonic()
    with _store_lock:
        _purge_expired_locked(now)
        sess = _sessions.get(session_id)
        if sess is None:
            raise TurnError(404, "Session expired. Start again.")
        return sess


def _validate_language(lang: str | None, fallback: Language = "en") -> Language:
    if lang is None:
        return fallback
    if lang not in ("en", "hinglish"):
        raise TurnError(422, "Language must be 'en' or 'hinglish'.")
    return lang


def _compact_line(text: str) -> str:
    norm = mathparse._normalize(text)
    return re.sub(r"\s+", "", norm).lower()


def _format_num(val: Fraction | float | None) -> str:
    if val is None:
        return ""
    if isinstance(val, Fraction):
        if val.denominator == 1:
            return str(val.numerator)
        return f"{val.numerator}/{val.denominator}"
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.4g}"


def _format_root_val(val: float) -> str:
    if abs(val - round(val)) < 1e-7:
        return str(int(round(val)))
    frac = Fraction(val).limit_denominator(1000)
    if abs(float(frac) - val) < 1e-7:
        return f"{frac.numerator}/{frac.denominator}"
    return f"{val:.4g}"


def _build_forbidden_lines(roots: list[complex] | tuple[complex, ...], var: str) -> list[str]:
    real_vals: list[float] = []
    for r in roots:
        if abs(r.imag) < 1e-7:
            real_vals.append(float(r.real))
    out: list[str] = []
    for v in real_vals:
        out.append(f"{var}={_format_root_val(v)}")
    if len(real_vals) == 2:
        r1, r2 = real_vals
        s1 = _format_root_val(r1)
        s2 = _format_root_val(r2)
        out.append(f"{var}={s1} or {var}={s2}")
        out.append(f"{var}={s2} or {var}={s1}")
        if abs(r1 - round(r1)) < 1e-7 and abs(r2 - round(r2)) < 1e-7:
            i1, i2 = int(round(r1)), int(round(r2))
            if i1 != i2:
                f1 = var if i1 == 0 else f"({var}{'-' if i1 > 0 else '+'}{abs(i1)})"
                f2 = var if i2 == 0 else f"({var}{'-' if i2 > 0 else '+'}{abs(i2)})"
                out.append(f"{f1}{f2}=0")
                out.append(f"{f2}{f1}=0")
    return out


def _active_forbidden(session: Session) -> tuple[list[complex], list[str]]:
    roots = list(session.forbidden_roots)
    lines = list(session.forbidden_lines)
    if session.coach.phase == "prove" and session.twin:
        try:
            t_sol = solset(session.twin, var=session.var)
            if not t_sol.is_all:
                roots.extend(t_sol.roots)
                lines.extend(_build_forbidden_lines(t_sol.roots, session.var))
        except ParseError:
            pass
    return roots, lines


def _safe_msg(session: Session, msg: str, fallback: str) -> str:
    roots, lines = _active_forbidden(session)
    return guard.sanitize_message(
        msg,
        fallback,
        forbidden_roots=roots,
        forbidden_lines=lines,
        var=session.var,
    )


def _prev_line_for_index(session: Session, idx: int | None) -> str:
    if idx is None:
        return _last_checked_line(session)
    for i in range(idx - 1, -1, -1):
        if i < len(session.verdicts) and session.verdicts[i] != "unchecked":
            return session.lines[i]
    return session.question


def _last_checked_line(session: Session) -> str:
    for i in range(len(session.lines) - 1, -1, -1):
        if i >= len(session.verdicts) or session.verdicts[i] != "unchecked":
            return session.lines[i]
    return session.question


def _prev_lhs_for_line(line_text: str, var: str) -> Expr | None:
    try:
        branches = parse_line(line_text, var=var)
        return branches[-1][0] if branches else None
    except ParseError:
        return None


def _chain_context(
    base_question: str,
    lines: list[str],
    verdicts: list[str] | None,
    idx: int | None,
    var: str,
) -> tuple[str, Expr | None, Expr | None]:
    """Return (prev_line, lhs_before_prev, lhs_after_prev) before index idx."""
    last_line = base_question
    lhs_before_prev: Expr | None = None
    lhs_after_prev = _prev_lhs_for_line(base_question, var)

    limit = len(lines) if idx is None else min(idx, len(lines))
    for i in range(limit):
        if verdicts is not None and i < len(verdicts) and verdicts[i] == "unchecked":
            continue
        line_text = lines[i]
        try:
            branches = parse_line(line_text, var=var, prev_lhs=lhs_after_prev)
        except ParseError:
            continue
        lhs_before_prev = lhs_after_prev
        lhs_after_prev = branches[-1][0] if branches else lhs_after_prev
        last_line = line_text
    return last_line, lhs_before_prev, lhs_after_prev


def _make_twin(
    session: Session,
    tag: str,
    avoid: SolutionSet | list[complex] | tuple[complex, ...],
) -> str:
    return twins.make(tag, rng=session.rng, avoid_roots=avoid, var=session.var)


def _build_card(session: Session) -> CardOut:
    status = "understood" if session.coach.phase == "understood" else "not_yet"
    avoid: list[complex] = list(session.forbidden_roots)
    if session.twin:
        try:
            t_sol = solset(session.twin, var=session.var)
            avoid.extend(t_sol.roots)
        except ParseError:
            pass
    try_next = _make_twin(session, session.root_tag, avoid)
    return messages.build_card(
        status=status,
        root_tag=session.root_tag,
        language=session.language,
        try_next=try_next,
        all_correct=session.all_correct,
        picked_right=session.picked_right,
        probed=session.probed,
        fixed=session.fixed,
        solved_twin=session.solved_twin,
        looked_back=session.looked_back,
        var=session.var,
    )


def _finalize_end(session: Session, msg_key: str) -> None:
    session.stage = "done"
    session.ask = None
    session.visual = None
    if session.distressed:
        session.coach.phase = "not_yet"
        session.card = None
        session.message = messages.say("distress", session.language)
        return
    if session.card is None:
        session.card = _build_card(session)
    raw = messages.say(msg_key, session.language)
    session.message = _safe_msg(session, raw, raw)


def _start_break_test(session: Session, *, allow_find_another: bool) -> BreakProbe | None:
    if session.active is None:
        return None
    prev_line, lhs_before_prev, _ = _chain_context(
        session.question,
        session.lines,
        session.verdicts,
        session.active,
        session.var,
    )
    broken_line = session.lines[session.active]
    try:
        probe = break_test(
            prev_line,
            broken_line,
            session.question,
            var=session.var,
            used_values=session.used_probe_values,
            allow_find_another=allow_find_another,
            prev_lhs=lhs_before_prev,
        )
    except ParseError:
        return None

    if probe is not None:
        session.probe_shown = True
        if probe.value is not None:
            session.used_probe_values.add(probe.value)
    return probe


def _format_probe_message(session: Session, probe: BreakProbe, prefix: str = "") -> str:
    if probe.mode == "substitute":
        body = messages.say(
            "substitute",
            session.language,
            var=session.var,
            value=probe.value,
            prev_line=probe.prev_line,
        )
    elif probe.mode == "find_another":
        body = messages.say(
            "find_another",
            session.language,
            prev_line=probe.prev_line,
        )
    else:
        body = messages.say(
            "compare",
            session.language,
            value=probe.value,
            prev_line=probe.prev_line,
        )
    combined = f"{prefix} {body}".strip() if prefix else body
    fallback = messages.say("probe_fallback", session.language)
    return _safe_msg(session, combined, fallback)


def _pick_small_example(session: Session, prefix: str = "") -> str:
    cands = messages.SMALL_CANDIDATES.get(session.tag)
    if not cands:
        # Unknown/general tag falls back to pointing to the line at level 3
        line_ref = session.broken or _last_checked_line(session)
        body = messages.say("locate", session.language, line=line_ref)
        combined = f"{prefix} {body}".strip() if prefix else body
        return _safe_msg(session, combined, body)

    forbidden = tuple(session.forbidden_roots)
    for cand in cands:
        cand_roots = cand.get("roots", ())
        if any(_in_roots(complex(r), forbidden, tol=1e-6) for r in cand_roots):
            continue
        raw = cand[session.language].format(var=session.var)
        combined = f"{prefix} {raw}".strip() if prefix else raw
        fallback = messages.say("locate", session.language, line=session.broken or _last_checked_line(session))
        if guard.is_safe_output(
            combined,
            forbidden_roots=session.forbidden_roots,
            forbidden_lines=session.forbidden_lines,
            var=session.var,
        ):
            return combined

    # All small examples collided with forbidden roots -> fall back to rule sentence
    prev_line = _prev_line_for_index(session, session.active)
    rule_msg = messages.say_scaffold(
        "rule",
        session.tag,
        session.language,
        try_idx=0,
        var=session.var,
        prev_line=prev_line,
    )
    combined = f"{prefix} {rule_msg}".strip() if prefix else rule_msg
    return _safe_msg(session, combined, rule_msg)


def _pick_area_tile_param(session: Session) -> int:
    forbidden = tuple(session.forbidden_roots)
    candidates = [2, 3, 4, 5, 6, 7]
    for a in candidates:
        k = a + 2
        r1 = complex(k - a)
        r2 = complex(-k - a)
        if not _in_roots(r1, forbidden, tol=1e-6) and not _in_roots(r2, forbidden, tol=1e-6):
            return a
    return 2


def _render_fix_level(session: Session, prefix_key: str | None = None) -> None:
    prefix = messages.say(prefix_key, session.language) if prefix_key else ""
    level = session.coach.level
    try_idx = session.coach.tries
    prev_line = _prev_line_for_index(session, session.active)
    target_line = session.broken or _last_checked_line(session)

    session.visual = None
    session.ask = None

    if level == 0:
        probe = _start_break_test(session, allow_find_another=True)
        if probe is not None:
            session.ask = probe
            session.message = _format_probe_message(session, probe, prefix=prefix)
            return
        body = messages.say("locate", session.language, line=target_line)
        combined = f"{prefix} {body}".strip() if prefix else body
        session.message = _safe_msg(session, combined, body)
        return

    if level == 1:
        body = messages.say("locate", session.language, line=target_line)
        combined = f"{prefix} {body}".strip() if prefix else body
        session.message = _safe_msg(session, combined, body)
        return

    if level == 2:
        # If a Break Test was already shown for this broken line, try a fresh value or compare move first
        prefer_new = bool(session.used_probe_values or session.probe_shown)
        probe = _start_break_test(session, allow_find_another=not prefer_new)
        if probe is None and prefer_new:
            probe = _start_break_test(session, allow_find_another=True)
        if probe is not None:
            session.ask = probe
            session.message = _format_probe_message(session, probe, prefix=prefix)
            return
        body = messages.say("locate", session.language, line=target_line)
        combined = f"{prefix} {body}".strip() if prefix else body
        session.message = _safe_msg(session, combined, body)
        return

    if level == 3:
        session.message = _pick_small_example(session, prefix=prefix)
        return

    if level == 4:
        if session.tag == "square_over_sum":
            a = _pick_area_tile_param(session)
            session.visual = VisualSpec(
                kind="area_tiles",
                a=a,
                var=session.var,
                constant=a * a,
            )
            body = messages.say_scaffold(
                "picture",
                "square_over_sum",
                session.language,
                try_idx=try_idx,
                var=session.var,
                a=a,
                c=a * a,
                two_a=2 * a,
            )
        else:
            body = messages.say_scaffold(
                "picture",
                session.tag,
                session.language,
                try_idx=try_idx,
                var=session.var,
                prev_line=prev_line,
                line=target_line,
            )
        combined = f"{prefix} {body}".strip() if prefix else body
        fallback = messages.say("locate", session.language, line=target_line)
        session.message = _safe_msg(session, combined, fallback)
        return

    # Level 5: one-sentence rule
    body = messages.say_scaffold(
        "rule",
        session.tag,
        session.language,
        try_idx=try_idx,
        var=session.var,
        prev_line=prev_line,
        line=target_line,
    )
    combined = f"{prefix} {body}".strip() if prefix else body
    fallback = messages.say("locate", session.language, line=target_line)
    session.message = _safe_msg(session, combined, fallback)


def _expected_input(session: Session) -> InputMode:
    if session.stage == "confirm":
        return "confirm"
    phase = session.coach.phase
    if phase in ("understood", "not_yet"):
        return "none"
    if phase == "suspect":
        return "tap"
    if phase == "fix" and session.ask is not None:
        return "number"
    return "line"


def _project_view(session: Session) -> View:
    phase: Phase
    if session.stage == "confirm":
        phase = "confirm"
    else:
        phase = session.coach.phase

    use_twin_board = phase == "prove" or (
        phase in ("understood", "not_yet") and bool(session.twin)
    )
    v_question = session.twin if use_twin_board else session.question
    v_lines = list(session.twin_lines) if use_twin_board else list(session.lines)
    v_marks = dict(session.twin_marks) if use_twin_board else dict(session.marks)
    v_unsure = dict(session.unsure) if phase == "confirm" else {}
    v_visual = session.visual if phase == "fix" else None
    v_card = (
        session.card
        if (phase in ("understood", "not_yet") and not session.distressed)
        else None
    )

    return View(
        session_id=session.id,
        phase=phase,
        message=session.message,
        question=v_question,
        lines=v_lines,
        unsure=v_unsure,
        marks=v_marks,
        input=_expected_input(session),
        language=session.language,
        visual=v_visual,
        card=v_card,
    )


def view(session_or_id: Session | str) -> View:
    """Return the public View projection for a Session or session_id."""
    if isinstance(session_or_id, Session):
        return _project_view(session_or_id)
    sess = _get_session(session_or_id)
    with sess.lock:
        sess.last_active = time.monotonic()
        return _project_view(sess)


def create_session(read_result: ReadResult, language: str = "en") -> View:
    """Create a new in-memory session in the 'confirm' stage."""
    lang = _validate_language(language)
    if not read_result.readable:
        raise TurnError(422, "I could not read clear maths there. Retake flat in good light.")

    now = time.monotonic()
    with _store_lock:
        _purge_expired_locked(now)
        if len(_sessions) >= MAX_SESSIONS:
            raise TurnError(429, "Too many active sessions. Please wait and try again.")

        sid = secrets.token_urlsafe(16)
        seed = secrets.randbits(32)
        unsure_map: dict[str, list[str]] = {}
        raw_lines: list[str] = []
        for idx, rl in enumerate(read_result.lines):
            raw_lines.append(rl.text)
            if rl.unsure:
                unsure_map[str(idx)] = list(rl.unsure)

        sess = Session(
            id=sid,
            language=lang,
            question=read_result.question,
            lines=raw_lines,
            unsure=unsure_map,
            message=messages.say("confirm", lang),
            stage="confirm",
            seed=seed,
            rng=random.Random(seed),
            last_active=now,
        )
        _sessions[sid] = sess
        return _project_view(sess)


def confirm(session_id: str, data: ConfirmIn) -> View:
    """Confirm (and optionally edit) the read question and lines, then run algebra check."""
    sess = _get_session(session_id)
    with sess.lock:
        sess.last_active = time.monotonic()
        if sess.stage != "confirm":
            raise TurnError(409, "Session has already been confirmed.")

        sess.language = _validate_language(data.language, fallback=sess.language)
        sess.requests += 1

        # Critical safety rule: run distress scan BEFORE mathparse
        if guard.has_distress(data.question) or any(
            guard.has_distress(line) for line in data.lines
        ):
            sess.distressed = True
            _finalize_end(sess, "distress")
            return _project_view(sess)

        question = data.question.strip()
        if not question:
            raise TurnError(422, "Please enter the question before confirming.")

        clean_lines = [ln.strip() for ln in data.lines if isinstance(ln, str) and ln.strip()]
        var = detect_var(question)

        try:
            q_branches = parse_line(question, var=var)
            q_sol = solset(q_branches, var=var)
        except (ParseError, ArithmeticError) as exc:
            raise TurnError(422, f"I cannot check this question yet: {exc}") from exc

        if q_sol.is_all:
            raise TurnError(
                422,
                "I cannot check this question yet: every number satisfies it.",
            )
        if not any(lhs.has_var or rhs.has_var for lhs, rhs in q_branches):
            raise TurnError(
                422,
                "I cannot check this question yet: there is no variable to solve for.",
            )

        try:
            chain = check_chain(question, clean_lines, var=var)
        except (ParseError, ArithmeticError) as exc:
            raise TurnError(422, f"I cannot check this question yet: {exc}") from exc

        sess.question = question
        sess.lines = clean_lines
        sess.unsure = {}
        sess.verdicts = list(chain.verdicts)
        sess.active = chain.active
        sess.var = chain.var
        sess.stage = "coach"
        sess.forbidden_roots = list(q_sol.roots)
        sess.forbidden_lines = _build_forbidden_lines(q_sol.roots, chain.var)

        if chain.active is None:
            last_lhs = None
            if clean_lines:
                _, _, last_lhs = _chain_context(
                    question,
                    clean_lines,
                    chain.verdicts,
                    len(clean_lines) - 1,
                    chain.var,
                )
            is_complete = (
                bool(clean_lines)
                and chain.verdicts[-1] == "holds"
                and is_solved_form(clean_lines[-1], var=chain.var, prev_lhs=last_lhs)
            )
            sess.marks = {
                str(i): v for i, v in enumerate(chain.verdicts) if v == "holds"
            }
            # Be honest when a line could not be parsed: never claim it "holds".
            any_unchecked = "unchecked" in chain.verdicts
            if is_complete:
                sess.all_correct = True
                sess.coach = CoachState(phase="prove", level=0, tries=0, turns=0, twins=0)
                sess.twin = _make_twin(sess, "none", q_sol)
                sess.twin_lines = []
                sess.twin_marks = {}
                raw_msg = messages.say(
                    "prove_enter_from_correct_unchecked"
                    if any_unchecked
                    else "prove_enter_from_correct",
                    sess.language,
                    twin=sess.twin,
                )
                sess.message = _safe_msg(sess, raw_msg, raw_msg)
            else:
                sess.broken = ""
                sess.coach = CoachState(phase="fix", level=0, tries=0, turns=0, twins=0)
                key = "unfinished_unchecked" if any_unchecked else "unfinished"
                sess.message = _safe_msg(
                    sess,
                    messages.say(key, sess.language),
                    messages.say(key, sess.language),
                )
            return _project_view(sess)

        # Broken or rounded line found at chain.active
        idx = chain.active
        prev_line, lhs_before_prev, _ = _chain_context(
            question,
            clean_lines,
            chain.verdicts,
            idx,
            chain.var,
        )
        sess.broken = clean_lines[idx]
        detected_tag = tagger.tag(
            prev_line,
            sess.broken,
            var=chain.var,
            prev_lhs=lhs_before_prev,
        )
        sess.tag = detected_tag
        sess.root_tag = detected_tag

        if len(clean_lines) == 1:
            sess.marks = {"0": chain.verdicts[0]}
            sess.coach = CoachState(phase="fix", level=0, tries=0, turns=0, twins=0)
            if chain.verdicts[0] == "rounded":
                raw = messages.say("rounded", sess.language)
                sess.message = _safe_msg(sess, raw, raw)
            else:
                _render_fix_level(sess)
            return _project_view(sess)

        # Multi-line working -> enter suspect phase without revealing verdicts
        sess.marks = {}
        sess.coach = CoachState(phase="suspect", level=0, tries=0, turns=0, twins=0)
        if chain.verdicts[idx] == "rounded":
            key = "suspect_rounded"
        elif idx > 0 and chain.verdicts[idx - 1] == "unchecked":
            key = "suspect_after_unchecked"
        else:
            key = "suspect"
        raw = messages.say(key, sess.language)
        sess.message = _safe_msg(sess, raw, raw)
        return _project_view(sess)


def turn(session_id: str, data: TurnIn) -> View:
    """Process one student turn in suspect, fix, or prove phase."""
    sess = _get_session(session_id)
    with sess.lock:
        sess.last_active = time.monotonic()

        if sess.stage == "confirm":
            raise TurnError(409, "Please confirm your lines first.")
        if sess.stage == "done" or sess.coach.phase in ("understood", "not_yet"):
            raise TurnError(409, "This session is already finished.")

        sess.language = _validate_language(data.language, fallback=sess.language)

        # Critical safety rule: run distress scan BEFORE mathparse or action checks
        if guard.has_distress(data.value):
            sess.distressed = True
            _finalize_end(sess, "distress")
            return _project_view(sess)

        if sess.requests >= MAX_REQUESTS:
            sess.coach.phase = "not_yet"
            _finalize_end(sess, "not_yet")
            return _project_view(sess)

        expected = _expected_input(sess)
        kind = data.kind

        if kind == "tap" and expected != "tap":
            raise TurnError(409, "Line selection is not expected right now.")
        if kind == "number" and expected != "number":
            raise TurnError(409, "A numeric check is not expected right now.")
        if kind == "line" and expected != "line":
            if expected == "number":
                raise TurnError(409, "Answer the number check first.")
            raise TurnError(409, "A math line is not expected right now.")

        sess.requests += 1

        try:
            if kind == "tap":
                _handle_tap(sess, data.value)
            elif kind == "number":
                _handle_number(sess, data.value)
            elif kind == "line":
                _handle_line(sess, data.value)
            elif kind in ("idk", "tell_me"):
                _handle_help_request(sess, kind)
            else:  # pragma: no cover
                raise TurnError(422, f"Unsupported turn kind: {kind!r}")
        except (ParseError, ArithmeticError) as exc:
            # Last-resort mapping: a maths edge case must never surface as a 500
            raise TurnError(422, f"I cannot check that yet: {exc}") from exc

        # Enforce end-of-session card or request cap
        if sess.coach.phase == "understood":
            _finalize_end(sess, "understood")
        elif sess.coach.phase == "not_yet":
            _finalize_end(sess, "not_yet")
        elif sess.requests >= MAX_REQUESTS:
            sess.coach.phase = "not_yet"
            _finalize_end(sess, "not_yet")

        return _project_view(sess)


def _handle_tap(session: Session, value: str) -> None:
    raw = value.strip()
    # ASCII digits only: str.isdigit() also accepts '²' or '٣', which int() rejects
    if not re.fullmatch(r"[0-9]{1,3}", raw):
        raise TurnError(422, "Invalid line index.")
    idx = int(raw)
    if idx < 0 or idx >= len(session.lines):
        raise TurnError(422, "Line index out of range.")

    session.looked_back = True
    active = session.active
    if active is None:  # pragma: no cover
        raise TurnError(409, "No broken line to pick.")

    if idx == active:
        session.picked_right = True
        session.coach = coach.step(session.coach, "pick_right")
        session.marks = {str(active): session.verdicts[active]}
        if session.coach.phase == "not_yet":
            return
        if session.verdicts[active] == "rounded":
            session.ask = None
            msg = messages.say("rounded", session.language)
            session.message = _safe_msg(session, msg, msg)
        else:
            _render_fix_level(session)
        return

    # Wrong pick -> level 1 (locate) and reveal the active broken line
    session.coach = coach.step(session.coach, "pick_wrong")
    session.marks = {str(active): session.verdicts[active]}
    tapped_verdict = session.verdicts[idx]
    if tapped_verdict in ("holds", "carried"):
        session.marks[str(idx)] = tapped_verdict

    if session.coach.phase == "not_yet":
        return

    active_line = session.lines[active]
    if tapped_verdict == "holds":
        key = "pick_wrong_holds"
    elif tapped_verdict == "carried":
        key = "pick_wrong_carried"
    elif tapped_verdict == "unchecked":
        key = "pick_wrong_unchecked"
    else:
        key = "pick_wrong_other_broke"

    raw_msg = messages.say(key, session.language, line=active_line)
    fallback = messages.say("locate", session.language, line=active_line)
    session.message = _safe_msg(session, raw_msg, fallback)


def _handle_number(session: Session, value: str) -> None:
    probe = session.ask
    if probe is None:  # pragma: no cover
        raise TurnError(409, "No numeric probe is active.")

    try:
        parsed_val = parse_probe_number(value)
    except ParseError as exc:
        raise TurnError(422, f"I cannot read that number: {exc}") from exc

    if probe.mode in ("substitute", "compare"):
        ok = probe.expected is not None and same_number(value, probe.expected)
    else:
        # find_another: value must satisfy prev_line and NOT satisfy broken line
        _, lhs_before_prev, prev_lhs = _chain_context(
            session.question,
            session.lines,
            session.verdicts,
            session.active,
            session.var,
        )
        prev_sol = solset(probe.prev_line, var=session.var, prev_lhs=lhs_before_prev)
        broken_branches = parse_line(session.broken, var=session.var, prev_lhs=prev_lhs)
        broken_sol = solset(broken_branches, var=session.var)
        c_val = complex(float(parsed_val))
        ok = (not prev_sol.is_all and _in_roots(c_val, prev_sol.roots, tol=1e-6)) and (
            not broken_sol.is_all and not _in_roots(c_val, broken_sol.roots, tol=1e-6)
        )

    if ok:
        session.probed = True
        session.coach = coach.step(session.coach, "probe_ok")
        session.ask = None
        if session.coach.phase == "not_yet":
            return
        if probe.mode == "substitute":
            raw_msg = messages.say(
                "probe_ok_substitute",
                session.language,
                expected=_format_num(probe.expected),
                rhs=_format_num(probe.rhs_value),
            )
        elif probe.mode == "find_another":
            raw_msg = messages.say("probe_ok_find_another", session.language)
        else:
            raw_msg = messages.say(
                "probe_ok_compare",
                session.language,
                expected=_format_num(probe.expected),
            )
        fallback = messages.say("ok_line", session.language)
        session.message = _safe_msg(session, raw_msg, fallback)
        return

    # Wrong probe answer -> reset number prompt and advance help level
    session.coach = coach.step(session.coach, "bad")
    session.ask = None
    if session.coach.phase == "not_yet":
        return
    _render_fix_level(session)


def _handle_line(session: Session, value: str) -> None:
    text = value.strip()
    if not text:
        raise TurnError(422, "Please write a math line.")

    if session.coach.phase == "prove":
        prev_line, lhs_before_prev, prev_lhs = _chain_context(
            session.twin,
            session.twin_lines,
            None,
            None,
            session.var,
        )
    else:
        prev_line, lhs_before_prev, prev_lhs = _chain_context(
            session.question,
            session.lines,
            session.verdicts,
            session.active,
            session.var,
        )

    try:
        prev_branches = parse_line(prev_line, var=session.var, prev_lhs=lhs_before_prev)
        if prev_branches:
            prev_lhs = prev_branches[-1][0]
        curr_branches = parse_line(text, var=session.var, prev_lhs=prev_lhs)
        # Validate solvability (e.g., surd degree/denom constraints)
        solset(curr_branches, var=session.var)
    except ParseError as exc:
        raise TurnError(422, f"I cannot read that line: {exc}") from exc

    # 1. Exact same line check (no progress made)
    if _compact_line(text) == _compact_line(prev_line):
        raw_msg = messages.say("same_line", session.language)
        session.message = _safe_msg(session, raw_msg, raw_msg)
        return

    verdict = check_step(prev_branches, curr_branches, var=session.var)

    # 2. Rounding nudge (distinct from broke)
    if verdict == "rounded":
        raw_msg = messages.say("rounded", session.language)
        session.message = _safe_msg(session, raw_msg, raw_msg)
        return

    # 3. Broken step
    if verdict == "broke":
        if session.coach.phase == "prove":
            session.coach = coach.step(session.coach, "twin_fail")
            if session.coach.phase == "not_yet":
                return
            _regenerate_twin(session, "prove_retry")
            return

        # fix phase broke
        new_tag = tagger.tag(
            prev_line,
            text,
            var=session.var,
            prev_lhs=lhs_before_prev,
        )
        session.tag = new_tag
        if session.active is not None:
            idx = session.active
            session.lines = session.lines[: idx + 1]
            session.lines[idx] = text
            session.verdicts = session.verdicts[: idx + 1]
            session.verdicts[idx] = "broke"
            session.marks = {k: v for k, v in session.marks.items() if int(k) < idx}
            session.marks[str(idx)] = "broke"
            session.broken = text
        else:
            if session.root_tag == "none":
                session.root_tag = new_tag
            session.lines.append(text)
            session.verdicts.append("broke")
            idx = len(session.lines) - 1
            session.active = idx
            session.broken = text
            session.marks[str(idx)] = "broke"

        session.coach = coach.step(session.coach, "bad")
        if session.coach.phase == "not_yet":
            return
        _render_fix_level(session)
        return

    # 4. Holds — enforce anti-guess barrier before accepting solved form
    if is_guess_barrier(prev_line, text, var=session.var, prev_lhs=lhs_before_prev):
        raw_msg = messages.say("guess_barrier", session.language, var=session.var)
        session.message = _safe_msg(session, raw_msg, raw_msg)
        return

    solved = is_solved_form(text, var=session.var, prev_lhs=prev_lhs)

    if session.coach.phase == "prove":
        session.twin_lines.append(text)
        session.twin_marks[str(len(session.twin_lines) - 1)] = "holds"
        if solved:
            session.solved_twin = True
            session.coach = coach.step(session.coach, "twin_ok")
        else:
            session.coach = coach.step(session.coach, "ok_line")
            if session.coach.phase != "not_yet":
                raw_msg = messages.say("prove_ok_line", session.language)
                session.message = _safe_msg(session, raw_msg, raw_msg)
        return

    # fix phase holds
    session.fixed = True
    session.visual = None
    session.ask = None

    if session.active is not None:
        idx = session.active
        session.lines = session.lines[: idx + 1]
        session.lines[idx] = text
        session.verdicts = session.verdicts[: idx + 1]
        session.verdicts[idx] = "holds"
        session.marks = {k: v for k, v in session.marks.items() if int(k) < idx}
        session.marks[str(idx)] = "holds"
        session.active = None
        session.broken = ""
        session.tag = "none"
        session.used_probe_values.clear()
        session.probe_shown = False
    else:
        session.lines.append(text)
        session.verdicts.append("holds")
        session.marks[str(len(session.lines) - 1)] = "holds"

    if solved:
        session.coach = coach.step(session.coach, "ok_done")
        if session.coach.phase == "not_yet":
            return
        session.twin = _make_twin(session, session.root_tag, session.forbidden_roots)
        session.twin_lines = []
        session.twin_marks = {}
        raw_msg = messages.say("prove_enter_from_fix", session.language, twin=session.twin)
        fallback = messages.say("prove_enter_from_fix", session.language, twin=session.twin)
        session.message = _safe_msg(session, raw_msg, fallback)
        return

    session.coach = coach.step(session.coach, "ok_line")
    if session.coach.phase == "not_yet":
        return
    raw_msg = messages.say("ok_line", session.language)
    session.message = _safe_msg(session, raw_msg, raw_msg)


def _regenerate_twin(session: Session, msg_key: str, prefix_key: str | None = None) -> None:
    avoid = list(session.forbidden_roots)
    if session.twin:
        try:
            t_sol = solset(session.twin, var=session.var)
            avoid.extend(t_sol.roots)
        except ParseError:
            pass
    session.twin = _make_twin(session, session.root_tag, avoid)
    session.twin_lines = []
    session.twin_marks = {}
    body = messages.say(msg_key, session.language, twin=session.twin)
    if prefix_key:
        prefix = messages.say(prefix_key, session.language)
        raw_msg = f"{prefix} {body}".strip()
    else:
        raw_msg = body
    session.message = _safe_msg(session, raw_msg, body)


def _handle_help_request(session: Session, kind: str) -> None:
    event = "idk" if kind == "idk" else "ask_answer"
    prefix_key = "idk_prefix" if kind == "idk" else "refuse"
    prev_phase = session.coach.phase
    session.coach = coach.step(session.coach, event)
    session.ask = None

    if session.coach.phase == "not_yet":
        return

    if prev_phase == "suspect":
        if session.active is not None:
            session.marks = {str(session.active): session.verdicts[session.active]}
        _render_fix_level(session, prefix_key=prefix_key)
        return

    if prev_phase == "fix":
        _render_fix_level(session, prefix_key=prefix_key)
        return

    if prev_phase == "prove":
        _regenerate_twin(
            session,
            "prove_retry_idk",
            prefix_key="refuse" if kind == "tell_me" else None,
        )


def card(session_id: str) -> View:
    """Return the final View with Mistake Card populated (or 409 if unfinished)."""
    sess = _get_session(session_id)
    with sess.lock:
        sess.last_active = time.monotonic()
        if sess.stage == "confirm" or sess.coach.phase not in ("understood", "not_yet"):
            raise TurnError(409, "Session is not finished yet.")
        if not sess.distressed and sess.card is None:
            sess.card = _build_card(sess)
        return _project_view(sess)
