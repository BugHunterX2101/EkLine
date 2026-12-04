"""Regression tests for deep-audit fixes across parser, checker, engine, images, reader, guard, and server."""

from __future__ import annotations

import http.client
import json
import os
import struct
import threading
import unittest
from fractions import Fraction
from unittest import mock

from app import checker, engine, guard, images, main, mathparse, reader, server
from app.models import ConfirmIn, ReadLine, ReadResult, TurnIn
from app.reader import FakeReader, OpenAIReader, ReaderError
from tests.test_api import _build_multipart
from tests.test_images import _png_chunk


class TestAuditRegressions(unittest.TestCase):
    def setUp(self) -> None:
        engine.clear_sessions()
        server.reset_rate_limits()

    def tearDown(self) -> None:
        engine.clear_sessions()
        server.reset_rate_limits()

    def test_mathparse_superscript_4_and_case_insensitive_keywords(self) -> None:
        s_deg4 = checker.solset("x\u2074 - 16 = 0")
        self.assertTrue(
            checker.same_solset(
                s_deg4,
                checker.SolutionSet(False, (-2 + 0j, 2 + 0j, -2j, 2j)),
            )
        )

        # Mobile auto-capitalization of Or / Sqrt
        self.assertEqual(mathparse.detect_var("x = 5 Or x = -2"), "x")
        self.assertEqual(
            checker.solset("x = 5 Or x = -2"),
            checker.solset("x = 5 or x = -2"),
        )
        self.assertEqual(
            checker.solset("t = Sqrt(16)", var="t"),
            checker.solset("t = 4", var="t"),
        )

    def test_checker_eval_lhs_fraction_with_var_in_denom_and_large_cubic(self) -> None:
        # Must not fail by evaluating at 0 first when Fraction is passed
        self.assertEqual(checker.eval_lhs("1/x = 2", Fraction(1, 2)), Fraction(2))

        # Large irrational cubic root (~125.9921) beyond old radius=100 cap
        s_cubic = checker.solset("x^3 - 2000000 = 0")
        self.assertEqual(len(s_cubic.roots), 3)
        expected_real = 2_000_000.0 ** (1.0 / 3.0)
        self.assertTrue(any(abs(r - expected_real) < 1e-6 for r in s_cubic.roots))

    def test_confirm_with_unchecked_line_before_bare_rhs_solved_form(self) -> None:
        rr = ReadResult(
            question="x^2 = 9",
            lines=[
                ReadLine("x = 3, -3"),
                ReadLine("checking both"),
                ReadLine("3, -3"),
            ],
            readable=True,
        )
        v0 = engine.create_session(rr, language="en")
        v1 = engine.confirm(
            v0.session_id,
            ConfirmIn(
                question="x^2 = 9",
                lines=["x = 3, -3", "checking both", "3, -3"],
                language="en",
            ),
        )
        self.assertEqual(v1.phase, "prove")

    def test_find_another_handles_bare_rhs_broken_line(self) -> None:
        rr = ReadResult(question="x^2 = 16", lines=[ReadLine("4")], readable=True)
        v0 = engine.create_session(rr, language="en")
        v1 = engine.confirm(
            v0.session_id,
            ConfirmIn(question="x^2 = 16", lines=["4"], language="en"),
        )
        self.assertEqual(v1.phase, "fix")
        self.assertEqual(v1.input, "number")

        # Answering with missing root -4 must succeed without ParseError
        v2 = engine.turn(v0.session_id, TurnIn(kind="number", value="-4"))
        self.assertEqual(v2.phase, "fix")
        self.assertEqual(v2.input, "line")

    def test_tag_resets_after_broken_line_repaired_keeping_root_tag(self) -> None:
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
        # Tap broken line 0 -> answer Break Test (find_another: -8) -> repair line
        v_tap = engine.turn(v0.session_id, TurnIn(kind="tap", value="0"))
        self.assertEqual(v_tap.input, "number")
        engine.turn(v0.session_id, TurnIn(kind="number", value="-8"))
        engine.turn(v0.session_id, TurnIn(kind="line", value="x^2 + 6x + 9 = 25"))

        sess = engine._get_session(v0.session_id)
        self.assertIsNone(sess.active)
        self.assertEqual(sess.tag, "none")
        self.assertEqual(sess.root_tag, "square_over_sum")

        # Climbing to level 4 on the next step must NOT show square_over_sum area tiles again
        for _ in range(4):
            v = engine.turn(v0.session_id, TurnIn(kind="idk"))
        self.assertIsNone(v.visual)

    def test_max_requests_cap_blocks_422_spam(self) -> None:
        rr = ReadResult(question="2x + 1 = 5", lines=[], readable=True)
        v0 = engine.create_session(rr, language="en")
        engine.confirm(v0.session_id, ConfirmIn(question="2x + 1 = 5", lines=[]))
        # Confirm used 1 request; submit 59 invalid lines (422) -> reaches MAX_REQUESTS=60
        for _ in range(engine.MAX_REQUESTS - 1):
            with self.assertRaises(engine.TurnError) as ctx:
                engine.turn(v0.session_id, TurnIn(kind="line", value="bad ???"))
            self.assertEqual(ctx.exception.status_code, 422)

        # Next request hits cap and terminates cleanly in not_yet
        v_end = engine.turn(v0.session_id, TurnIn(kind="line", value="bad ???"))
        self.assertEqual(v_end.phase, "not_yet")
        self.assertEqual(v_end.input, "none")

    def test_guard_blocks_zero_root_factored_line_and_hinglish_distress(self) -> None:
        lines = engine._build_forbidden_lines([0j, 5 + 0j], "x")
        self.assertIn("x(x-5)=0", lines)
        self.assertFalse(
            guard.is_safe_output(
                "Just write x(x - 5) = 0",
                forbidden_roots=[0, 5],
                forbidden_lines=lines,
                var="x",
            )
        )
        self.assertTrue(guard.has_distress("main jeena nahi chahta"))
        self.assertTrue(guard.has_distress("zindagi khatam karni hai"))

    def test_truncated_png_without_iend_rejected_in_pure_python_mode(self) -> None:
        ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
        truncated_png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
        with self.assertRaises(images.ImageError) as ctx:
            images._strip_png_metadata(truncated_png)
        self.assertEqual(ctx.exception.status_code, 415)

    def test_reader_json_schema_compliant_and_local_limits_enforced(self) -> None:
        schema_text = json.dumps(reader.READ_RESULT_JSON_SCHEMA)
        self.assertNotIn("maxLength", schema_text)
        self.assertNotIn("maxItems", schema_text)

        # Oversized question (>120 chars) still rejected locally by ReadResult validation
        over_120 = "x" * 121
        r = OpenAIReader(
            api_key="sk-test",
            retries=0,
            transport=lambda *_: {
                "output_text": json.dumps({"readable": True, "question": over_120, "lines": []})
            },
        )
        with self.assertRaises(ReaderError):
            r.read([b"\xff\xd8\xff"])

    def test_rate_limiter_and_security_headers_over_http(self) -> None:
        os.environ["EKLINE_QUIET_LOGS"] = "1"
        srv = server.create_http_server(host="127.0.0.1", port=0, reader=FakeReader())
        port = srv.server_port
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with mock.patch.dict(
                os.environ,
                {"SESSION_RATE_LIMIT_PER_MIN": "2", "TRUST_PROXY": "1"},
                clear=False,
            ):
                for expected_status in (200, 200, 429):
                    ctype, body = _build_multipart(fields={"language": "en"})
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST",
                        "/session",
                        body=body,
                        headers={"Content-Type": ctype, "X-Forwarded-For": "203.0.113.9"},
                    )
                    resp = conn.getresponse()
                    resp.read()
                    hdrs = {k.lower(): v for k, v in resp.getheaders()}
                    conn.close()
                    self.assertEqual(resp.status, expected_status)
                    self.assertIn("camera=(self)", hdrs.get("permissions-policy", ""))
                    self.assertEqual(hdrs.get("x-permitted-cross-domain-policies"), "none")

                # Different client IP still allowed
                ctype, body = _build_multipart(fields={"language": "en"})
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request(
                    "POST",
                    "/session",
                    body=body,
                    headers={"Content-Type": ctype, "X-Forwarded-For": "203.0.113.10"},
                )
                resp = conn.getresponse()
                resp.read()
                conn.close()
                self.assertEqual(resp.status, 200)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_bare_rhs_chain_confirm_and_find_another_number_turn(self) -> None:
        view = engine.create_session(
            ReadResult(readable=True, question="x^2 = 16", lines=[]),
            language="en",
        )
        v_confirm = engine.confirm(
            view.session_id,
            ConfirmIn(
                question="x^2 = 16",
                lines=["x = 4 or -4", "4 or -4", "4"],
                language="en",
            ),
        )
        self.assertEqual(v_confirm.phase, "suspect")
        self.assertEqual(v_confirm.input, "tap")

        v_tap = engine.turn(
            view.session_id,
            TurnIn(kind="tap", value="2", language="en"),
        )
        self.assertEqual(v_tap.phase, "fix")
        self.assertEqual(v_tap.input, "number")

        v_num = engine.turn(
            view.session_id,
            TurnIn(kind="number", value="-4", language="en"),
        )
        self.assertEqual(v_num.phase, "fix")
        self.assertEqual(v_num.input, "line")

    def test_fastapi_head_routes_and_cache_control_on_errors(self) -> None:
        if main.FastAPI is None:
            self.skipTest("FastAPI not installed in stdlib environment")
        from fastapi.testclient import TestClient

        client = TestClient(main.create_app(FakeReader()))
        for path in ("/health", "/", "/static/app.js"):
            r_head = client.head(path)
            self.assertEqual(r_head.status_code, 200, path)
            self.assertEqual(r_head.headers.get("cache-control"), "no-store", path)

        r_404 = client.get("/nonexistent-route")
        self.assertEqual(r_404.status_code, 404)
        self.assertEqual(r_404.headers.get("cache-control"), "no-store")


if __name__ == "__main__":
    unittest.main()
