"""Pure finite state machine for Ek Line coaching turns.

Contains no algebra, no text templates, and no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CoachPhase = Literal["suspect", "fix", "prove", "understood", "not_yet"]
CoachEvent = Literal[
    "pick_right",
    "pick_wrong",
    "probe_ok",
    "ok_line",
    "ok_done",
    "bad",
    "idk",
    "ask_answer",
    "twin_ok",
    "twin_fail",
]

MAX_LEVEL = 5
MAX_TURNS = 24
MAX_TWINS = 2


@dataclass
class CoachState:
    phase: CoachPhase = "suspect"
    level: int = 0
    tries: int = 0
    turns: int = 0
    twins: int = 0


def allowance(level: int) -> int:
    """Wrong replies allowed before advancing a level."""
    return 1 if level <= 3 else 2


def _cap_turns(state: CoachState) -> CoachState:
    if state.phase != "understood" and state.turns >= MAX_TURNS:
        return CoachState(
            phase="not_yet",
            level=state.level,
            tries=state.tries,
            turns=state.turns,
            twins=state.twins,
        )
    return state


def step(state: CoachState, event: CoachEvent | str) -> CoachState:
    """Advance the coaching state machine by one event without mutating input."""
    if state.phase in ("understood", "not_yet"):
        return CoachState(
            phase=state.phase,
            level=state.level,
            tries=state.tries,
            turns=state.turns,
            twins=state.twins,
        )

    if state.turns >= MAX_TURNS:
        return CoachState(
            phase="not_yet",
            level=state.level,
            tries=state.tries,
            turns=state.turns,
            twins=state.twins,
        )

    next_turns = state.turns + 1
    phase = state.phase
    level = state.level
    tries = state.tries
    twins = state.twins

    if event == "pick_right":
        nxt = CoachState(phase="fix", level=0, tries=0, turns=next_turns, twins=twins)
        return _cap_turns(nxt)

    if event == "pick_wrong":
        nxt = CoachState(phase="fix", level=1, tries=0, turns=next_turns, twins=twins)
        return _cap_turns(nxt)

    if event == "probe_ok":
        nxt = CoachState(
            phase="fix" if phase == "suspect" else phase,
            level=level,
            tries=0,
            turns=next_turns,
            twins=twins,
        )
        return _cap_turns(nxt)

    if event == "ok_line":
        if phase == "prove":
            nxt = CoachState(phase="prove", level=level, tries=0, turns=next_turns, twins=twins)
        else:
            nxt = CoachState(
                phase="fix",
                level=max(0, level - 1),
                tries=0,
                turns=next_turns,
                twins=twins,
            )
        return _cap_turns(nxt)

    if event == "ok_done":
        if phase == "prove":
            return CoachState(
                phase="understood",
                level=level,
                tries=0,
                turns=next_turns,
                twins=twins,
            )
        nxt = CoachState(phase="prove", level=0, tries=0, turns=next_turns, twins=twins)
        return _cap_turns(nxt)

    if event == "twin_ok":
        return CoachState(
            phase="understood",
            level=level,
            tries=0,
            turns=next_turns,
            twins=twins,
        )

    if event == "twin_fail":
        new_twins = twins + 1
        new_phase: CoachPhase = "not_yet" if new_twins >= MAX_TWINS else "prove"
        nxt = CoachState(
            phase=new_phase,
            level=0,
            tries=0,
            turns=next_turns,
            twins=new_twins,
        )
        return _cap_turns(nxt)

    if event in ("idk", "ask_answer"):
        if phase == "prove":
            new_twins = twins + 1
            new_phase_p: CoachPhase = "not_yet" if new_twins >= MAX_TWINS else "prove"
            nxt = CoachState(
                phase=new_phase_p,
                level=0,
                tries=0,
                turns=next_turns,
                twins=new_twins,
            )
            return _cap_turns(nxt)

        new_level = level + 1
        new_phase_f: CoachPhase = "not_yet" if new_level > MAX_LEVEL else "fix"
        nxt = CoachState(
            phase=new_phase_f,
            level=new_level,
            tries=0,
            turns=next_turns,
            twins=twins,
        )
        return _cap_turns(nxt)

    if event == "bad":
        new_tries = tries + 1
        new_level = level
        if new_tries >= allowance(level):
            new_level += 1
            new_tries = 0
        if new_level > MAX_LEVEL:
            new_phase_b: CoachPhase = "not_yet"
        elif phase == "suspect":
            new_phase_b = "fix"
        else:
            new_phase_b = phase
        nxt = CoachState(
            phase=new_phase_b,
            level=new_level,
            tries=new_tries,
            turns=next_turns,
            twins=twins,
        )
        return _cap_turns(nxt)

    raise ValueError(f"Unknown coach event: {event!r}")
