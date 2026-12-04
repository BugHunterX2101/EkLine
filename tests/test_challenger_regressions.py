"""Adversarial regression tests authored by teamwork_challenger."""

from __future__ import annotations

import json
import os
import socket
import threading
import unittest

from app import engine, guard, server
from app.models import ConfirmIn, ReadLine, ReadResult
from app.reader import FakeReader


class TestChallengerRegressions(unittest.TestCase):
    def setUp(self) -> None:
        engine.clear_sessions()

    def test_guard_no_false_positive_on_substring_equations(self) -> None:
        # "x=0" must not match the tail of "x^2-4x=0"
        self.assertTrue(
            guard.is_safe_output(
                "One solution disappeared here. Can you find another number that makes x^2 - 4x = 0 true?",
                forbidden_roots=[0j, 4 + 0j],
                forbidden_lines=["x=0", "x=4"],
                var="x",
            )
        )
        # "x=5" must not match "2x=5"
        self.assertTrue(
            guard.is_safe_output(
                "Look at 2x = 5 — what did you do from the line above?",
                forbidden_roots=[5 + 0j],
                forbidden_lines=["x=5"],
                var="x",
            )
        )
        # "x=1" must not match prefix of "x=12"
        self.assertTrue(
            guard.is_safe_output(
                "Look at x = 12 — what did you do from the line above?",
                forbidden_roots=[1 + 0j],
                forbidden_lines=["x=1"],
                var="x",
            )
        )

    def test_divided_by_variable_find_another_prompt_matches_number_input(self) -> None:
        for broken_line in ("x = 4", "x - 4 = 0"):
            with self.subTest(broken_line=broken_line):
                engine.clear_sessions()
                s = engine.create_session(
                    ReadResult(question="x^2 - 4x = 0", lines=[ReadLine(broken_line)]),
                    language="en",
                )
                v = engine.confirm(
                    s.session_id,
                    ConfirmIn(question="x^2 - 4x = 0", lines=[broken_line], language="en"),
                )
                self.assertEqual(v.phase, "fix")
                self.assertEqual(v.input, "number")
                self.assertIn("x^2 - 4x = 0", v.message)
                self.assertNotIn("Rewrite your line", v.message)

    def test_guard_blocks_leading_dot_decimal_explicit_mul_and_hinglish_leaks(self) -> None:
        self.assertFalse(
            guard.is_safe_output(
                "Try x = .5",
                forbidden_roots=[0.5],
                forbidden_lines=["x=1/2"],
                var="x",
            )
        )
        self.assertFalse(
            guard.is_safe_output(
                "Just write (x - 5) * (x + 2) = 0",
                forbidden_roots=[5, -2],
                forbidden_lines=["(x-5)(x+2)=0"],
                var="x",
            )
        )
        self.assertFalse(
            guard.is_safe_output(
                "x ki value 5 hai",
                forbidden_roots=[5, -2],
                forbidden_lines=["x=5 or x=-2"],
                var="x",
            )
        )
        self.assertFalse(
            guard.is_safe_output(
                "x barabar -2 hai",
                forbidden_roots=[5, -2],
                forbidden_lines=["x=5 or x=-2"],
                var="x",
            )
        )

    def test_guard_blocks_decimal_roots_in_prose_and_hinglish_claims(self) -> None:
        # claim_pat must not truncate clauses at decimal points like 0.5 or .5
        for msg, roots in (
            ("The answer is 0.5", [0.5]),
            ("The answer is .5", [0.5]),
            ("roots are 1.5 and 2.5", [1.5, 2.5]),
            ("x ki value 0.5 hai", [0.5]),
            ("x ka maan .5 hai", [0.5]),
        ):
            with self.subTest(msg=msg):
                self.assertFalse(
                    guard.is_safe_output(msg, forbidden_roots=roots, var="x")
                )

    def test_chunked_encoding_rejects_negative_chunk_size(self) -> None:
        os.environ["EKLINE_QUIET_LOGS"] = "1"
        srv = server.create_http_server(host="127.0.0.1", port=0, reader=FakeReader())
        port = srv.server_port
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
                sock.sendall(
                    b"POST /session HTTP/1.1\r\n"
                    b"Host: 127.0.0.1\r\n"
                    b"Content-Type: multipart/form-data; boundary=abc\r\n"
                    b"Transfer-Encoding: chunked\r\n"
                    b"Connection: close\r\n\r\n"
                    b"-5\r\n\r\n0\r\n\r\n"
                )
                chunks = []
                while True:
                    piece = sock.recv(4096)
                    if not piece:
                        break
                    chunks.append(piece)
            raw = b"".join(chunks)
            head, body = raw.split(b"\r\n\r\n", 1)
            status_line = head.split(b"\r\n", 1)[0].decode("ascii")
            self.assertIn("400", status_line)
            detail = json.loads(body.decode("utf-8")).get("detail", "").lower()
            self.assertIn("chunk", detail)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_guard_blocks_word_minus_or_negative_before_numeric_root(self) -> None:
        # "minus 0.5" / "negative 2" before digits/decimals must negate the extracted value
        cases = [
            ("The answer is minus 0.5", [-0.5]),
            ("x = minus 0.5", [-0.5]),
            ("x = minus 5", [-5]),
            ("The answer is minus 5", [-5]),
            ("x is negative 2", [-2]),
            ("The answer is negative 0.25", [-0.25]),
            ("x ki value minus 5 hai", [-5]),
        ]
        for msg, roots in cases:
            with self.subTest(msg=msg):
                self.assertFalse(
                    guard.is_safe_output(msg, forbidden_roots=roots, var="x")
                )

    def test_multipart_rejects_empty_quoted_boundary(self) -> None:
        with self.assertRaises(server.HttpError) as ctx:
            server.parse_multipart_form('multipart/form-data; boundary=""', b'--""--\r\n')
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
