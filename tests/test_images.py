"""Black-box unit tests for app.images (RAM-only validation, limits, metadata strip)."""

from __future__ import annotations

import builtins
import io
import struct
import tempfile
import unittest
import zlib
from unittest import mock

from app import images
from app.images import ImageError


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def make_png(
    width: int = 4,
    height: int = 4,
    *,
    extra_chunks: list[tuple[bytes, bytes]] | None = None,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    # 4x4 RGB scanlines (valid zlib stream for small dimensions)
    if width <= 64 and height <= 64:
        raw_rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    else:
        raw_rows = b"\x00\xff\x00\x00"
    idat = zlib.compress(raw_rows)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out.extend(_png_chunk(b"IHDR", ihdr))
    for ctype, cdata in extra_chunks or ():
        out.extend(_png_chunk(ctype, cdata))
    out.extend(_png_chunk(b"IDAT", idat))
    out.extend(_png_chunk(b"IEND", b""))
    return bytes(out)


def make_jpeg(
    width: int = 16,
    height: int = 12,
    *,
    exif_payload: bytes | None = b"Exif\x00\x00SecretCamera",
    comment_payload: bytes | None = b"SecretComment",
) -> bytes:
    if images.Image is not None and width <= 256 and height <= 256:
        img = images.Image.new("RGB", (width, height), (240, 238, 230))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        raw = buf.getvalue()
        # Inject APP1 / COM right after SOI (\xff\xd8)
        inject = bytearray()
        if exif_payload is not None:
            seg = exif_payload
            inject.extend(b"\xff\xe1" + struct.pack(">H", len(seg) + 2) + seg)
        if comment_payload is not None:
            seg = comment_payload
            inject.extend(b"\xff\xfe" + struct.pack(">H", len(seg) + 2) + seg)
        return raw[:2] + bytes(inject) + raw[2:]

    out = bytearray(b"\xff\xd8")
    # APP0 JFIF
    jfif = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    out.extend(b"\xff\xe0" + struct.pack(">H", len(jfif) + 2) + jfif)
    if exif_payload is not None:
        out.extend(b"\xff\xe1" + struct.pack(">H", len(exif_payload) + 2) + exif_payload)
    if comment_payload is not None:
        out.extend(b"\xff\xfe" + struct.pack(">H", len(comment_payload) + 2) + comment_payload)
    # SOF0
    sof = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    out.extend(b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof)
    # Minimal SOS + scan + EOI
    sos = b"\x01\x01\x00\x00\x3f\x00"
    out.extend(b"\xff\xda" + struct.pack(">H", len(sos) + 2) + sos + b"\x00\x01\xff\xd9")
    return bytes(out)


def make_webp(
    width: int = 16,
    height: int = 12,
    *,
    exif_payload: bytes | None = b"SecretWebpExif",
    xmp_payload: bytes | None = b"<x:xmpmeta>SecretXMP</x:xmpmeta>",
) -> bytes:
    if images.Image is not None and width <= 256 and height <= 256:
        img = images.Image.new("RGB", (width, height), (240, 238, 230))
        buf = io.BytesIO()
        img.save(buf, format="WEBP")
        raw = buf.getvalue()
        chunks: list[tuple[bytes, bytes]] = []
        pos = 12
        while pos + 8 <= len(raw):
            cid = raw[pos : pos + 4]
            csize = struct.unpack_from("<I", raw, pos + 4)[0]
            payload = raw[pos + 8 : pos + 8 + csize]
            chunks.append((cid, payload))
            pos += 8 + csize + (csize & 1)
        if exif_payload is not None:
            chunks.append((b"EXIF", exif_payload))
        if xmp_payload is not None:
            chunks.append((b"XMP ", xmp_payload))
        body = bytearray(b"WEBP")
        for cid, payload in chunks:
            body.extend(cid + struct.pack("<I", len(payload)) + payload)
            if len(payload) & 1:
                body.append(0)
        return b"RIFF" + struct.pack("<I", len(body)) + bytes(body)

    # Pure VP8X + VP8L minimal container
    flags = 0x08 | 0x04  # EXIF + XMP bits
    vp8x = struct.pack("<B3s", flags, b"\x00\x00\x00")
    vp8x += (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    packed_wh = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    vp8l = b"\x2f" + struct.pack("<I", packed_wh) + b"\x00\x00"

    chunks = [(b"VP8X", vp8x), (b"VP8L", vp8l)]
    if exif_payload is not None:
        chunks.append((b"EXIF", exif_payload))
    if xmp_payload is not None:
        chunks.append((b"XMP ", xmp_payload))

    body = bytearray(b"WEBP")
    for cid, payload in chunks:
        body.extend(cid + struct.pack("<I", len(payload)) + payload)
        if len(payload) & 1:
            body.append(0)
    return b"RIFF" + struct.pack("<I", len(body)) + bytes(body)


class TestImageFormatAndLimits(unittest.TestCase):
    def test_valid_jpeg_png_webp_accepted_and_metadata_stripped(self) -> None:
        jpeg = make_jpeg(16, 12, exif_payload=b"Exif\x00\x00SecretAuthor", comment_payload=b"PrivateNote")
        clean_jpeg = images.prepare(jpeg)
        self.assertEqual(images.detect_format(clean_jpeg), "jpeg")
        self.assertNotIn(b"SecretAuthor", clean_jpeg)
        self.assertNotIn(b"PrivateNote", clean_jpeg)
        self.assertNotIn(b"\xff\xe1", clean_jpeg)
        self.assertNotIn(b"\xff\xfe", clean_jpeg)

        png = make_png(
            4,
            4,
            extra_chunks=[(b"tEXt", b"Author\x00SecretName"), (b"eXIf", b"SecretExif")],
        )
        clean_png = images.prepare(png)
        self.assertIn(images.detect_format(clean_png), ("png", "jpeg"))
        self.assertNotIn(b"SecretName", clean_png)
        self.assertNotIn(b"SecretExif", clean_png)
        self.assertNotIn(b"tEXt", clean_png)
        self.assertNotIn(b"eXIf", clean_png)

        webp = make_webp(16, 12, exif_payload=b"SecretWebpExif", xmp_payload=b"SecretXMP")
        clean_webp = images.prepare(webp)
        self.assertIn(images.detect_format(clean_webp), ("webp", "jpeg"))
        self.assertNotIn(b"SecretWebpExif", clean_webp)
        self.assertNotIn(b"SecretXMP", clean_webp)
        self.assertNotIn(b"EXIF", clean_webp)
        self.assertNotIn(b"XMP ", clean_webp)

    def test_unsupported_formats_rejected_with_415(self) -> None:
        heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heicmif1"
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="10"/></svg>'
        xml_svg = b'<?xml version="1.0"?><svg></svg>'
        gif = b"GIF89a\x01\x00\x01\x00\x00\x00\x00;"
        cases = [b"", b"not an image", heic, svg, xml_svg, gif, b"\x89PNG\r\n\x1a\nbroken"]
        for raw in cases:
            with self.subTest(prefix=raw[:16]):
                with self.assertRaises(ImageError) as ctx:
                    images.prepare(raw)
                self.assertEqual(ctx.exception.status_code, 415)

    def test_over_8mb_rejected_with_413(self) -> None:
        base_png = make_png(4, 4)
        oversized = base_png + b"\x00" * (images.MAX_IMAGE_BYTES - len(base_png) + 1)
        self.assertGreater(len(oversized), images.MAX_IMAGE_BYTES)
        with self.assertRaises(ImageError) as ctx:
            images.prepare(oversized)
        self.assertEqual(ctx.exception.status_code, 413)

    def test_over_20mp_rejected_with_413(self) -> None:
        # 5000 x 5000 = 25,000,000 pixels > 20,000,000
        big_png = make_png(5000, 5000)
        with self.assertRaises(ImageError) as ctx_png:
            images.prepare(big_png)
        self.assertEqual(ctx_png.exception.status_code, 413)

        big_jpeg = make_jpeg(5000, 5000)
        with self.assertRaises(ImageError) as ctx_jpg:
            images.prepare(big_jpeg)
        self.assertEqual(ctx_jpg.exception.status_code, 413)

        # Pure VP8X header with 5000x5000 > 20MP
        vp8x = struct.pack("<B3s", 0, b"\x00\x00\x00") + (4999).to_bytes(3, "little") + (4999).to_bytes(3, "little")
        vp8l = b"\x2f" + struct.pack("<I", 0) + b"\x00\x00"
        body = b"WEBP" + b"VP8X" + struct.pack("<I", len(vp8x)) + vp8x + b"VP8L" + struct.pack("<I", len(vp8l)) + vp8l
        big_webp = b"RIFF" + struct.pack("<I", len(body)) + body
        with self.assertRaises(ImageError) as ctx_webp:
            images.prepare(big_webp)
        self.assertEqual(ctx_webp.exception.status_code, 413)

    def test_zero_disk_writes_during_prepare(self) -> None:
        png = make_png(4, 4, extra_chunks=[(b"tEXt", b"Key\x00Val")])
        jpeg = make_jpeg(16, 12)
        with (
            mock.patch.object(builtins, "open", side_effect=AssertionError("open() called")),
            mock.patch.object(tempfile, "NamedTemporaryFile", side_effect=AssertionError("temp file created")),
            mock.patch.object(tempfile, "mkstemp", side_effect=AssertionError("mkstemp called")),
            mock.patch.object(tempfile, "TemporaryFile", side_effect=AssertionError("TemporaryFile called")),
        ):
            clean_p = images.prepare(png)
            clean_j = images.prepare(jpeg)
        self.assertTrue(len(clean_p) > 0)
        self.assertTrue(len(clean_j) > 0)


if __name__ == "__main__":
    unittest.main()
