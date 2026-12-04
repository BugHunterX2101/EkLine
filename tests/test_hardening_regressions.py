"""Regression tests for the hardening pass: parser limits, engine error mapping,
twin root avoidance, card copy, and HTTP transport framing."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from fractions import Fraction

from app import checker, engine, messages, mathparse, twins
from app.engine import TurnError
from app.mathparse import ParseError
from app.models import ConfirmIn, ReadLine, ReadResult, TurnIn
from app.reader import FakeReader
from app.server import create_http_server, reset_rate_limits
from tests.test_api import _build_multipart

# Nested powers: 7 digits -> 28 -> 112 -> 448 digits, over the 400-digit cap.
NESTED_POWER = "x=((9999999^4)^4)^4"
# 3 x 112 = 336 digits: under the cap, but far past float range (~1e308).
FLOAT_OVERFLOW = "x=(9999999^4)^4*(9999999^4)^4*(9999999^4)^4"


class TestParserHardening(unittest.TestCase):
    def test_superscript_digits_map_to_exponents(self) -> None:
        self.assertEqual(checker.solset("x¹=3").roots, (3 + 0j,))
        with self.assertRaises(ParseError):
            checker.solset("x⁵=1")  # exponent 5 is above MAX_EXPONENT
        with self.assertRaises(ParseError):
            checker.solset("x=¹")  # a bare exponent with no base

    def test_non_ascii_digits_are_parse_errors_not_crashes(self) -> None:
        for text in ("x=٣", "x=３", "٣x=6"):  # Arabic-Indic 3, full-width 3
            with self.subTest(text=text), self.assertRaises(ParseError):
                checker.solset(text)

    def test_nested_power_is_rejected_quickly(self) -> None:
        code = (
            "from app import checker\n"
            "from app.mathparse import ParseError\n"
            "try:\n"
            f"    checker.solset({NESTED_POWER!r})\n"
            "    print('NO_ERROR')\n"
            "except ParseError:\n"
            "    print('PARSE_ERROR')\n"
        )
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        started = time.monotonic()
        out = subprocess.run(
            [sys.executable, "-c", code],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(out.stdout.strip(), "PARSE_ERROR", out.stderr)
        self.assertLess(time.monotonic() - started, 30)

    def test_reasonable_large_constants_still_work(self) -> None:
        s = checker.solset("(9999999x+9999999)^2=0")
        self.assertTrue(all(abs(r + 1) < 1e-6 for r in s.roots))

    def test_float_overflow_becomes_parse_error(self) -> None:
        with self.assertRaises(ParseError):
            checker.solset(FLOAT_OVERFLOW)

    def test_probe_helpers_do_not_leak_arithmetic_errors(self) -> None:
        self.assertFalse(checker.same_number(FLOAT_OVERFLOW[2:], 1))
        self.assertFalse(checker.same_number("1/0", 1))
        try:
            checker.parse_probe_number(FLOAT_OVERFLOW[2:])
        except ParseError:
            pass
        self.assertEqual(checker.parse_probe_number("-8"), Fraction(-8))

    def test_mag_is_tracked_on_every_node(self) -> None:
        expr = mathparse.parse_expr("(12x+3)^2", var="x")
        self.assertGreater(expr.mag, 0)
        self.assertLessEqual(expr.mag, mathparse.MAX_MAGNITUDE_DIGITS)


def _fix_flow_session() -> str:
    """Create a session that is waiting for a typed repair line."""
    rr = ReadResult(
        question="(x + 3)^2 = 25",
        lines=[ReadLine("x^2 + 9 = 25"), ReadLine("x^2 = 16")],
        readable=True,
    )
    v0 = engine.create_session(rr, language="en")
    engine.confirm(
        v0.session_id,
        ConfirmIn(question="(x + 3)^2 = 25", lines=["x^2 + 9 = 25", "x^2 = 16"]),
    )
    return v0.session_id


class TestEngineHardening(unittest.TestCase):
    def setUp(self) -> None:
        engine.clear_sessions()

    def tearDown(self) -> None:
        engine.clear_sessions()

    def test_tap_rejects_non_ascii_and_malformed_indices(self) -> None:
        for raw in ("²", "٣", "1e3", "-1", "9999", " 0x1"):
            with self.subTest(raw=raw):
                sid = _fix_flow_session()
                with self.assertRaises(TurnError) as ctx:
                    engine.turn(sid, TurnIn(kind="tap", value=raw))
                self.assertEqual(ctx.exception.status_code, 422)

    def test_confirm_with_huge_constant_question_is_422(self) -> None:
        rr = ReadResult(question="x^2 = 9", lines=[ReadLine("x = 3")], readable=True)
        v0 = engine.create_session(rr, language="en")
        with self.assertRaises(TurnError) as ctx:
            engine.confirm(
                v0.session_id,
                ConfirmIn(question=FLOAT_OVERFLOW, lines=["x = 3"]),
            )
        self.assertEqual(ctx.exception.status_code, 422)

    def test_unreadable_lines_are_never_reported_as_holding(self) -> None:
        cases = (
            [FLOAT_OVERFLOW],
            [NESTED_POWER],
            ["hello there"],
            ["x^2 = 9", "hello there"],
        )
        for lines in cases:
            for lang in ("en", "hinglish"):
                with self.subTest(lines=lines, lang=lang):
                    rr = ReadResult(question="x^2 = 9", lines=[ReadLine("x = 3")], readable=True)
                    v0 = engine.create_session(rr, language=lang)
                    v = engine.confirm(
                        v0.session_id,
                        ConfirmIn(question="x^2 = 9", lines=lines, language=lang),
                    )
                    self.assertEqual(v.phase, "fix")
                    self.assertEqual(v.input, "line")
                    self.assertNotIn("holds", v.message)
                    self.assertNotIn("saari lines sahi", v.message)
                    self.assertIn("check", v.message)

    def test_correct_answer_after_unreadable_line_says_it_was_skipped(self) -> None:
        rr = ReadResult(question="x^2 = 9", lines=[ReadLine("x = 3")], readable=True)
        v0 = engine.create_session(rr, language="en")
        v = engine.confirm(
            v0.session_id,
            ConfirmIn(question="x^2 = 9", lines=["hello there", "x = 3 or x = -3"]),
        )
        self.assertEqual(v.phase, "prove")
        self.assertNotIn("Every step", v.message)
        self.assertIn("skipped", v.message)

    def test_fully_readable_unfinished_work_keeps_original_message(self) -> None:
        rr = ReadResult(question="x^2 = 9", lines=[ReadLine("x = 3")], readable=True)
        v0 = engine.create_session(rr, language="en")
        v = engine.confirm(v0.session_id, ConfirmIn(question="x^2 = 9", lines=["x^2=9"]))
        self.assertEqual(v.message, "Every line so far holds. Write your next step.")

    def test_turn_line_with_huge_constant_is_422(self) -> None:
        sid = _fix_flow_session()
        engine.turn(sid, TurnIn(kind="tap", value="0"))
        v = engine.turn(sid, TurnIn(kind="number", value="-8"))
        self.assertEqual(v.input, "line")
        with self.assertRaises(TurnError) as ctx:
            engine.turn(sid, TurnIn(kind="line", value=NESTED_POWER))
        self.assertEqual(ctx.exception.status_code, 422)
        # The session is still usable afterwards.
        v2 = engine.turn(sid, TurnIn(kind="line", value="x^2 + 6x + 9 = 25"))
        self.assertNotEqual(v2.phase, "fix_error")


class TestTwinHardening(unittest.TestCase):
    def test_twins_never_repeat_avoided_nonzero_roots(self) -> None:
        avoid = [3, -3, 4, -4]
        for seed in range(300):
            eq = twins.make("lost_plus_minus", rng=seed, avoid_roots=avoid)
            roots = checker.solset(eq).roots
            for root in roots:
                if abs(root) > 1e-9:
                    self.assertFalse(
                        any(abs(root - a) < 1e-6 for a in avoid),
                        f"seed={seed} twin={eq} repeats an avoided root",
                    )

    def test_divided_by_variable_twin_avoids_previous_nonzero_root(self) -> None:
        for seed in range(200):
            eq = twins.make("divided_by_variable", rng=seed, avoid_roots=[0, 5])
            roots = checker.solset(eq).roots
            self.assertFalse(any(abs(r - 5) < 1e-6 for r in roots), eq)

    def test_twin_respects_custom_variable(self) -> None:
        eq = twins.make("lost_plus_minus", rng=7, avoid_roots=[2, -2], var="y")
        self.assertIn("y", eq)
        self.assertNotIn("x", eq)


class TestCardCopy(unittest.TestCase):
    def _card(self, **kw: object) -> object:
        base = dict(
            status="understood",
            root_tag="square_over_sum",
            language="en",
            try_next="x^2=4",
            all_correct=False,
            picked_right=True,
            probed=True,
            fixed=True,
            solved_twin=True,
            looked_back=False,
            var="x",
        )
        base.update(kw)
        return messages.build_card(**base)  # type: ignore[arg-type]

    def test_understood_not_yet_matches_how_the_session_went(self) -> None:
        self.assertEqual(
            self._card().not_yet,
            "Nothing for now — you fixed your step and solved a fresh one on your own.",
        )
        self.assertEqual(
            self._card(all_correct=True).not_yet,
            "None — you solved both cleanly.",
        )
        self.assertTrue(
            self._card(language="hinglish").not_yet.startswith("Abhi kuch nahi")
        )

    def test_ask_teacher_uses_the_session_variable(self) -> None:
        card = self._card(status="not_yet", root_tag="divided_by_variable", var="y")
        self.assertIn("by y?", card.ask_teacher)
        self.assertNotIn("{var}", card.ask_teacher)
        card2 = self._card(status="not_yet", root_tag="square_over_sum", var="t")
        self.assertIn("(t + a)^2", card2.ask_teacher)

    def test_lost_plus_minus_picture_has_no_broken_wording(self) -> None:
        card = self._card(status="not_yet", root_tag="lost_plus_minus")
        for text in (card.can_do, card.not_yet, card.ask_teacher):
            self.assertNotIn("{", text)


class TestTransportHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["EKLINE_QUIET_LOGS"] = "1"
        cls.server = create_http_server(host="127.0.0.1", port=0, reader=FakeReader())
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        engine.clear_sessions()
        reset_rate_limits()

    def _raw(self, payload: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as sock:
            sock.sendall(payload)
            chunks = []
            sock.settimeout(3)
            try:
                while True:
                    data = sock.recv(65536)
                    if not data:
                        break
                    chunks.append(data)
            except socket.timeout:
                pass
        return b"".join(chunks)

    def test_unread_body_cannot_smuggle_a_second_request(self) -> None:
        smuggled = b"GET /health HTTP/1.1\r\nHost: x\r\n\r\n"
        req = (
            b"POST /nope HTTP/1.1\r\nHost: x\r\nContent-Type: text/plain\r\n"
            b"Content-Length: " + str(len(smuggled)).encode() + b"\r\n\r\n" + smuggled
        )
        resp = self._raw(req)
        self.assertEqual(resp.count(b"HTTP/1."), 1, resp[:400])
        self.assertTrue(resp.startswith(b"HTTP/1.1 404") or resp.startswith(b"HTTP/1.0 404"))

    def test_content_length_with_transfer_encoding_is_400(self) -> None:
        req = (
            b"POST /session HTTP/1.1\r\nHost: x\r\nContent-Length: 4\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n"
        )
        resp = self._raw(req)
        self.assertIn(b" 400 ", resp.split(b"\r\n", 1)[0])
        self.assertEqual(resp.count(b"HTTP/1."), 1)

    def test_unsupported_method_returns_json_with_security_headers(self) -> None:
        resp = self._raw(b"PUT /session HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n")
        head, _, body = resp.partition(b"\r\n\r\n")
        self.assertIn(b" 501 ", head.split(b"\r\n", 1)[0])
        self.assertIn(b"content-security-policy", head.lower())
        self.assertIn("detail", json.loads(body.decode("utf-8")))

    def test_sample_session_ignores_garbage_photo(self) -> None:
        ctype, body = _build_multipart(
            fields={"sample": "aarav", "language": "en"},
            files=[("photos", "x.jpg", "image/jpeg", b"not an image at all")],
        )
        req = (
            b"POST /session HTTP/1.1\r\nHost: x\r\nConnection: close\r\n"
            b"Content-Type: " + ctype.encode() + b"\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
        )
        resp = self._raw(req)
        self.assertIn(b" 200 ", resp.split(b"\r\n", 1)[0], resp[:400])


if __name__ == "__main__":
    unittest.main()
