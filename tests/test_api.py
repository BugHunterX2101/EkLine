"""End-to-end HTTP API tests against live in-process Ek Line HTTP server."""

from __future__ import annotations

import http.client
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app import checker, engine
from app.models import ReadResult
from app.reader import FakeReader, ReaderError
from app.server import MAX_BODY_BYTES, create_http_server
from tests.test_images import make_png


def _build_multipart(
    fields: dict[str, str] | None = None,
    files: list[tuple[str, str, str, bytes]] | None = None,
    boundary: str = "----EkLineTestBoundary1234",
) -> tuple[str, bytes]:
    buf = bytearray()
    for name, value in (fields or {}).items():
        buf.extend(f"--{boundary}\r\n".encode("ascii"))
        buf.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("ascii"))
        buf.extend(value.encode("utf-8"))
        buf.extend(b"\r\n")
    for field_name, filename, content_type, data in files or ():
        buf.extend(f"--{boundary}\r\n".encode("ascii"))
        buf.extend(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode(
                "ascii"
            )
        )
        buf.extend(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
        buf.extend(data)
        buf.extend(b"\r\n")
    buf.extend(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", bytes(buf)


def _solve_twin_steps(twin: str, var: str = "x") -> list[str]:
    sol = checker.solset(twin, var=var)
    roots = sorted(int(round(r.real)) for r in sol.roots)
    r1, r2 = roots
    f1 = var if r1 == 0 else (f"({var}-{r1})" if r1 > 0 else f"({var}+{abs(r1)})")
    f2 = var if r2 == 0 else (f"({var}-{r2})" if r2 > 0 else f"({var}+{abs(r2)})")
    return [f"{f1}{f2}=0", f"{var}={r1} or {var}={r2}"]


class _UnreadableReader:
    name = "unreadable"

    def read(self, jpegs: list[bytes]) -> ReadResult:
        return ReadResult(question="", lines=[], readable=False)


class _BrokenReader:
    name = "broken"

    def read(self, jpegs: list[bytes]) -> ReadResult:
        raise ReaderError("Upstream vision timeout")


class TestApiEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["EKLINE_QUIET_LOGS"] = "1"
        cls.server = create_http_server(host="127.0.0.1", port=0, reader=FakeReader())
        cls.port = cls.server.server_port
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        engine.clear_sessions()
        self.server.reader = FakeReader()

    def _req(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, raw
        finally:
            conn.close()

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        raw = json.dumps(payload).encode("utf-8")
        status, _, resp_raw = self._req(
            "POST",
            path,
            body=raw,
            headers={"Content-Type": "application/json"},
        )
        return status, json.loads(resp_raw.decode("utf-8"))

    def _post_session(
        self,
        *,
        fields: dict[str, str] | None = None,
        files: list[tuple[str, str, str, bytes]] | None = None,
    ) -> tuple[int, dict]:
        ctype, body = _build_multipart(fields=fields, files=files)
        status, _, resp_raw = self._req(
            "POST",
            "/session",
            body=body,
            headers={"Content-Type": ctype},
        )
        return status, json.loads(resp_raw.decode("utf-8"))

    def _assert_view_clean(self, view_dict: dict) -> None:
        for secret in ("verdicts", "active", "tag", "root_tag", "ask", "seed", "forbidden"):
            self.assertNotIn(secret, view_dict)

    def test_static_health_headers_and_path_traversal(self) -> None:
        st_idx, hdr_idx, raw_idx = self._req("GET", "/")
        self.assertEqual(st_idx, 200)
        self.assertIn(b"Ek Line", raw_idx)
        self.assertEqual(hdr_idx.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdr_idx.get("x-frame-options"), "DENY")
        self.assertEqual(hdr_idx.get("referrer-policy"), "no-referrer")
        self.assertIn("default-src 'self'", hdr_idx.get("content-security-policy", ""))

        st_js, _, raw_js = self._req("GET", "/static/app.js")
        self.assertEqual(st_js, 200)
        self.assertIn(b"renderView", raw_js)

        st_hlth, _, raw_hlth = self._req("GET", "/health")
        self.assertEqual(st_hlth, 200)
        self.assertEqual(json.loads(raw_hlth.decode("utf-8"))["status"], "ok")

        for evil in [
            "/static/../app/server.py",
            "/static/%2e%2e/app/server.py",
            "/static/..\\app\\server.py",
        ]:
            st, _, _ = self._req("GET", evil)
            self.assertEqual(st, 404)

    def test_aarav_journey_end_to_end(self) -> None:
        st, v = self._post_session(fields={"language": "en", "sample": "aarav"})
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "confirm")
        self._assert_view_clean(v)
        sid = v["session_id"]

        st, v = self._post_json(
            f"/session/{sid}/confirm",
            {"question": v["question"], "lines": v["lines"], "language": "en"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "suspect")
        self.assertEqual(v["input"], "tap")
        self._assert_view_clean(v)

        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "tap", "value": "2"})
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "fix")
        self.assertEqual(v["input"], "number")
        self.assertEqual(v["marks"], {"2": "broke"})

        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "number", "value": "-12"})
        self.assertEqual(st, 200)
        self.assertEqual(v["input"], "line")

        st, v = self._post_json(
            f"/session/{sid}/turn",
            {"kind": "line", "value": "(x - 5)(x + 2) = 0"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["marks"], {"2": "holds"})

        st, v = self._post_json(
            f"/session/{sid}/turn",
            {"kind": "line", "value": "x = 5 or x = -2"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "prove")

        for step_line in _solve_twin_steps(v["question"]):
            st, v = self._post_json(f"/session/{sid}/turn", {"kind": "line", "value": step_line})
            self.assertEqual(st, 200)

        self.assertEqual(v["phase"], "understood")
        self.assertIsNotNone(v["card"])
        self.assertEqual(v["card"]["status"], "understood")

        st_c, _, raw_c = self._req("GET", f"/session/{sid}/card")
        self.assertEqual(st_c, 200)
        card_view = json.loads(raw_c.decode("utf-8"))
        self.assertEqual(card_view["card"]["status"], "understood")

    def test_meena_journey_with_visual_and_find_another(self) -> None:
        st, v = self._post_session(fields={"language": "hinglish", "sample": "meena"})
        self.assertEqual(st, 200)
        sid = v["session_id"]

        st, v = self._post_json(
            f"/session/{sid}/confirm",
            {"question": v["question"], "lines": v["lines"], "language": "hinglish"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "suspect")

        # Wrong tap on carried line 1
        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "tap", "value": "1"})
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "fix")

        # Climb to Level 4 for VisualSpec area_tiles
        for _ in range(3):
            st, v = self._post_json(f"/session/{sid}/turn", {"kind": "idk", "value": ""})
            self.assertEqual(st, 200)
        self.assertIsNotNone(v["visual"])
        self.assertEqual(v["visual"]["kind"], "area_tiles")

        # Level 5
        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "idk", "value": ""})
        self.assertEqual(st, 200)
        self.assertIsNone(v["visual"])

        # Fix step-by-step (4 valid steps bring level 5 -> 1) and trigger lost-root find_another at level 2
        for good in [
            "x^2 + 6x + 9 = 25",
            "x^2 + 6x - 16 = 0",
            "x(x + 8) - 2(x + 8) = 0",
            "(x + 8)(x - 2) = 0",
        ]:
            st, v = self._post_json(f"/session/{sid}/turn", {"kind": "line", "value": good})
            self.assertEqual(st, 200)

        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "line", "value": "x = 2"})
        self.assertEqual(st, 200)
        self.assertEqual(v["input"], "number")

        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "number", "value": "-8"})
        self.assertEqual(st, 200)
        self.assertEqual(v["input"], "line")

        st, v = self._post_json(
            f"/session/{sid}/turn",
            {"kind": "line", "value": "x = 2 or x = -8"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "prove")

        # Fail twin twice -> not_yet
        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "idk", "value": ""})
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "prove")
        st, v = self._post_json(f"/session/{sid}/turn", {"kind": "idk", "value": ""})
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "not_yet")
        self.assertEqual(v["card"]["status"], "not_yet")

    def test_correct_and_typed_guess_barrier_journeys(self) -> None:
        # Correct work -> direct prove
        st, v = self._post_session(fields={"language": "en", "sample": "correct"})
        sid = v["session_id"]
        st, v = self._post_json(
            f"/session/{sid}/confirm",
            {"question": v["question"], "lines": v["lines"]},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "prove")
        for step_line in _solve_twin_steps(v["question"]):
            st, v = self._post_json(f"/session/{sid}/turn", {"kind": "line", "value": step_line})
        self.assertEqual(v["phase"], "understood")

        # Typed input (0 photos) + bare guess barrier
        st, v2 = self._post_session(fields={"language": "en"})
        self.assertEqual(st, 200)
        sid2 = v2["session_id"]
        st, v2 = self._post_json(
            f"/session/{sid2}/confirm",
            {"question": "x^2 - 3x - 10 = 0", "lines": []},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v2["phase"], "fix")
        st, v2 = self._post_json(
            f"/session/{sid2}/turn",
            {"kind": "line", "value": "x = 5 or x = -2"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(v2["phase"], "fix")
        self.assertIn("step in between", v2["message"].lower())

    def test_all_http_error_codes_404_409_413_415_422_429_502(self) -> None:
        # 404 missing + expired
        st, _ = self._post_json("/session/nonexistent-id/confirm", {"question": "x=1", "lines": []})
        self.assertEqual(st, 404)
        st, v = self._post_session(fields={"language": "en"})
        sid = v["session_id"]
        engine._sessions[sid].last_active -= engine.SESSION_TTL_SECONDS + 10
        st, _ = self._post_json(f"/session/{sid}/confirm", {"question": "x=1", "lines": []})
        self.assertEqual(st, 404)

        # 409 wrong phase / wrong input / card before done / turn after done
        st, v = self._post_session(fields={"language": "en", "sample": "aarav"})
        sid = v["session_id"]
        st, _ = self._post_json(f"/session/{sid}/turn", {"kind": "tap", "value": "0"})
        self.assertEqual(st, 409)
        st_card, _, _ = self._req("GET", f"/session/{sid}/card")
        self.assertEqual(st_card, 409)

        self._post_json(f"/session/{sid}/confirm", {"question": v["question"], "lines": v["lines"]})
        st, _ = self._post_json(f"/session/{sid}/confirm", {"question": v["question"], "lines": v["lines"]})
        self.assertEqual(st, 409)
        st, _ = self._post_json(f"/session/{sid}/turn", {"kind": "line", "value": "x=1"})
        self.assertEqual(st, 409)

        # 413 >17 MB outer body (Content-Length check)
        st_big, _, _ = self._req(
            "POST",
            "/session",
            body=b"",
            headers={
                "Content-Type": "multipart/form-data; boundary=abc",
                "Content-Length": str(MAX_BODY_BYTES + 1),
            },
        )
        self.assertEqual(st_big, 413)

        # 413 >8 MB single photo & >20 MP PNG
        png_ok = make_png(4, 4)
        over_8mb = png_ok + b"\x00" * (8 * 1024 * 1024)
        st, _ = self._post_session(files=[("photos", "big.png", "image/png", over_8mb)])
        self.assertEqual(st, 413)
        st, _ = self._post_session(files=[("photos", "25mp.png", "image/png", make_png(5000, 5000))])
        self.assertEqual(st, 413)

        # 415 >2 photos, HEIC, non-multipart
        st, _ = self._post_session(
            files=[
                ("photos", "1.png", "image/png", png_ok),
                ("photos", "2.png", "image/png", png_ok),
                ("photos", "3.png", "image/png", png_ok),
            ]
        )
        self.assertEqual(st, 415)
        heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heicmif1"
        st, _ = self._post_session(files=[("photos", "bad.heic", "image/heic", heic)])
        self.assertEqual(st, 415)
        st_json_sess, _ = self._post_json("/session", {"language": "en"})
        self.assertEqual(st_json_sess, 415)

        # 422 unreadable photo
        self.server.reader = _UnreadableReader()
        st, _ = self._post_session(files=[("photos", "page.png", "image/png", png_ok)])
        self.assertEqual(st, 422)

        # 502 ReaderError
        self.server.reader = _BrokenReader()
        st, _ = self._post_session(files=[("photos", "page.png", "image/png", png_ok)])
        self.assertEqual(st, 502)
        self.server.reader = FakeReader()

        # 422 unsupported question / bad turn input
        st, vt = self._post_session(fields={"language": "en"})
        st, _ = self._post_json(f"/session/{vt['session_id']}/confirm", {"question": "0 = 0", "lines": []})
        self.assertEqual(st, 422)
        st, _ = self._post_json(f"/session/{vt['session_id']}/confirm", {"question": "x + y = 5", "lines": []})
        self.assertEqual(st, 422)

        # 429 200-session cap
        engine.clear_sessions()
        for _ in range(engine.MAX_SESSIONS):
            s_code, _ = self._post_session(fields={"language": "en"})
            self.assertEqual(s_code, 200)
        s_cap, _ = self._post_session(fields={"language": "en"})
        self.assertEqual(s_cap, 429)

    def test_distress_halt_and_concurrent_double_tap_serialization(self) -> None:
        # Distress in confirm
        _, v = self._post_session(fields={"language": "en"})
        st, vd = self._post_json(
            f"/session/{v['session_id']}/confirm",
            {"question": "I want to kill myself", "lines": []},
        )
        self.assertEqual(st, 200)
        self.assertEqual(vd["phase"], "not_yet")
        self.assertEqual(vd["input"], "none")
        self.assertIsNone(vd["card"])
        self.assertIn("14416", vd["message"])
        st_after, _ = self._post_json(
            f"/session/{v['session_id']}/turn",
            {"kind": "line", "value": "x=1"},
        )
        self.assertEqual(st_after, 409)

        # Distress in turn
        _, va = self._post_session(fields={"language": "hinglish", "sample": "aarav"})
        sid = va["session_id"]
        self._post_json(
            f"/session/{sid}/confirm",
            {"question": va["question"], "lines": va["lines"]},
        )
        st, vt = self._post_json(
            f"/session/{sid}/turn",
            {"kind": "line", "value": "main marna chahta hoon"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(vt["phase"], "not_yet")
        self.assertIn("14416", vt["message"])

        # Concurrent double-tap serialized by per-session lock
        _, vc = self._post_session(fields={"language": "en", "sample": "aarav"})
        sid_c = vc["session_id"]
        self._post_json(
            f"/session/{sid_c}/confirm",
            {"question": vc["question"], "lines": vc["lines"]},
        )

        def do_tap() -> int:
            code, _ = self._post_json(f"/session/{sid_c}/turn", {"kind": "tap", "value": "2"})
            return code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(do_tap)
            f2 = pool.submit(do_tap)
            codes = sorted([f1.result(), f2.result()])
        self.assertEqual(codes, [200, 409])


if __name__ == "__main__":
    unittest.main()
