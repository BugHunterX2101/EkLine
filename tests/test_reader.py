"""Black-box unit tests for app.reader (FakeReader, OpenAIReader, AnthropicReader)."""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from app import reader
from app.models import ReadResult
from app.reader import AnthropicReader, FakeReader, OpenAIReader, ReaderError


class TestFakeReader(unittest.TestCase):
    def test_samples_aarav_meena_correct_and_default(self) -> None:
        aarav = FakeReader(sample="aarav").read([])
        self.assertIsInstance(aarav, ReadResult)
        self.assertTrue(aarav.readable)
        self.assertEqual(aarav.question, "x^2-3x-10=0")
        self.assertEqual(len(aarav.lines), 4)
        self.assertEqual(aarav.lines[1].unsure, ["+"])
        self.assertEqual(aarav.lines[2].unsure, ["-"])

        meena = FakeReader(sample="meena").read([])
        self.assertTrue(meena.readable)
        self.assertEqual(meena.question, "(x+3)^2=25")
        self.assertEqual(len(meena.lines), 3)
        self.assertEqual(meena.lines[0].unsure, ["^2"])

        correct = FakeReader(sample="correct").read([])
        self.assertTrue(correct.readable)
        self.assertEqual(correct.question, "x^2-5x+6=0")
        self.assertTrue(all(ln.unsure == [] for ln in correct.lines))

        default = FakeReader().read([])
        self.assertEqual(default.question, aarav.question)

    def test_unknown_sample_raises_reader_error(self) -> None:
        with self.assertRaises(ReaderError):
            FakeReader(sample="unknown_student").read([])


class TestOpenAIReader(unittest.TestCase):
    def test_valid_json_extraction_and_payload_contract(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {
                "output_text": json.dumps(
                    {
                        "readable": True,
                        "question": "2x+1=5",
                        "lines": [{"text": "2x=4", "unsure": []}],
                    }
                )
            }

        r = OpenAIReader(api_key="sk-test", model="gpt-4o-mini", transport=fake_transport)
        res = r.read([b"\xff\xd8\xff\xe0fakejpeg"])
        self.assertTrue(res.readable)
        self.assertEqual(res.question, "2x+1=5")
        self.assertEqual(len(res.lines), 1)
        self.assertEqual(res.lines[0].text, "2x=4")
        self.assertFalse(captured["payload"]["store"])
        self.assertEqual(captured["payload"]["temperature"], 0)

    def test_code_fenced_and_output_parsed_shapes(self) -> None:
        r1 = OpenAIReader(
            api_key="sk-test",
            transport=lambda *_: {
                "output_parsed": {"readable": False, "question": "", "lines": []}
            },
        )
        self.assertFalse(r1.read([b"\xff\xd8\xff"]).readable)

        r2 = OpenAIReader(
            api_key="sk-test",
            transport=lambda *_: {
                "output": [
                    {
                        "content": [
                            {
                                "type": "output_text",
                                "text": '```json\n{"readable": true, "question": "x=2", "lines": []}\n```',
                            }
                        ]
                    }
                ]
            },
        )
        self.assertEqual(r2.read([b"\xff\xd8\xff"]).question, "x=2")

    def test_malformed_json_schema_error_and_transport_errors(self) -> None:
        for bad_resp in [
            {"output_text": "{not json"},
            {"output_text": json.dumps({"readable": "yes", "question": "x=1", "lines": []})},
            {"output": [{"content": [{"type": "refusal", "refusal": "cannot"}]}]},
            {"error": {"message": "bad"}},
            {},
        ]:
            with self.subTest(bad_resp=bad_resp):
                r = OpenAIReader(api_key="sk-test", retries=0, transport=lambda *_: bad_resp)
                with self.assertRaises(ReaderError):
                    r.read([b"\xff\xd8\xff"])

        def boom(*_):
            raise TimeoutError("timed out")

        r_timeout = OpenAIReader(api_key="sk-test", retries=1, transport=boom)
        with self.assertRaises(ReaderError):
            r_timeout.read([b"\xff\xd8\xff"])

    def test_missing_api_key_or_empty_images_raises_reader_error(self) -> None:
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            r = OpenAIReader(api_key="")
            with self.assertRaises(ReaderError):
                r.read([b"\xff\xd8\xff"])
            with self.assertRaises(ReaderError):
                r.read([])


class TestAnthropicReader(unittest.TestCase):
    def test_valid_extraction_and_payload_contract(self) -> None:
        captured: dict[str, object] = {}

        def fake_transport(url, headers, payload, timeout):
            captured["headers"] = headers
            captured["payload"] = payload
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "readable": True,
                                "question": "x^2=9",
                                "lines": [{"text": "x=3", "unsure": []}],
                            }
                        ),
                    }
                ]
            }

        r = AnthropicReader(api_key="sk-ant-test", transport=fake_transport)
        res = r.read([b"\x89PNG\r\n\x1a\n"])
        self.assertTrue(res.readable)
        self.assertEqual(res.question, "x^2=9")
        self.assertEqual(res.lines[0].text, "x=3")
        self.assertEqual(captured["headers"]["x-api-key"], "sk-ant-test")
        self.assertEqual(
            captured["payload"]["messages"][0]["content"][0]["source"]["media_type"],
            "image/png",
        )

    def test_errors_and_missing_key(self) -> None:
        for bad in [
            {"type": "error", "error": {"message": "fail"}},
            {"stop_reason": "refusal", "content": []},
            {"content": [{"type": "text", "text": "not-json"}]},
            {},
        ]:
            r = AnthropicReader(api_key="sk-ant", retries=0, transport=lambda *_: bad)
            with self.assertRaises(ReaderError):
                r.read([b"\xff\xd8\xff"])

        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}, clear=False):
            r_no_key = AnthropicReader(api_key="")
            with self.assertRaises(ReaderError):
                r_no_key.read([b"\xff\xd8\xff"])


class TestFromEnvAndNoGemini(unittest.TestCase):
    def test_from_env_and_no_gemini_adapter(self) -> None:
        self.assertFalse(hasattr(reader, "GeminiReader"))
        with mock.patch.dict(os.environ, {"READER": "fake"}, clear=False):
            self.assertIsInstance(reader.from_env(), FakeReader)
        with mock.patch.dict(os.environ, {"READER": "openai"}, clear=False):
            self.assertIsInstance(reader.from_env(), OpenAIReader)
        with mock.patch.dict(os.environ, {"READER": "anthropic"}, clear=False):
            self.assertIsInstance(reader.from_env(), AnthropicReader)
        with mock.patch.dict(os.environ, {"READER": "gemini"}, clear=False):
            with self.assertRaises(ReaderError):
                reader.from_env()


if __name__ == "__main__":
    unittest.main()
