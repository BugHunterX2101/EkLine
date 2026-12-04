"""In-memory image validation, dimension guard, and EXIF/metadata stripping.

Supports Pillow (EXIF transpose, resize <= 1600px, JPEG q=85 re-encode) when
installed, and falls back to pure-Python header inspection and metadata chunk
stripping using only the Python standard library. Never writes uploaded bytes
to disk.
"""

from __future__ import annotations

import io
import struct
import zlib

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
    from PIL.Image import DecompressionBombError
except ImportError:  # pragma: no cover - tested in stdlib-only mode
    Image = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]
    DecompressionBombError = Exception  # type: ignore[assignment,misc]

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_IMAGE_PIXELS = 20_000_000  # 20 MP
MAX_LONG_SIDE = 1600

_JPEG_SOF_MARKERS = frozenset(
    {
        0xC0,
        0xC1,
        0xC2,
        0xC3,
        0xC5,
        0xC6,
        0xC7,
        0xC9,
        0xCA,
        0xCB,
        0xCD,
        0xCE,
        0xCF,
    }
)

_HEIC_BRANDS = frozenset(
    {
        b"heic",
        b"heix",
        b"hevc",
        b"hevx",
        b"heim",
        b"heis",
        b"hevm",
        b"hevs",
        b"mif1",
        b"msf1",
    }
)


class ImageError(Exception):
    """Raised when an uploaded image fails size, format, or pixel checks."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


# Alias matching technical document naming
ImageRejected = ImageError


def detect_format(data: bytes) -> str:
    """Detect supported image format ('jpeg', 'png', 'webp') from magic bytes."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ImageError(415, "Invalid image payload.")

    raw = bytes(data)
    if not raw:
        raise ImageError(415, "Empty image file.")

    if raw[:3] == b"\xff\xd8\xff":
        return "jpeg"

    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"

    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"

    if len(raw) >= 12 and raw[4:8] == b"ftyp":
        brand = raw[8:12].lower()
        if brand in _HEIC_BRANDS:
            raise ImageError(
                415,
                "HEIC photos are not supported. Please convert or take a JPG, PNG, or WebP photo.",
            )

    head = raw[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        raise ImageError(415, "SVG images are not supported. Please use JPG, PNG, or WebP.")

    raise ImageError(415, "Unsupported image format. Please use JPG, PNG, or WebP.")


def _jpeg_dimensions(data: bytes) -> tuple[int, int]:
    n = len(data)
    pos = 2  # skip SOI (\xff\xd8)
    while pos < n:
        while pos < n and data[pos] != 0xFF:
            pos += 1
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1

        if marker == 0x00 or marker == 0x01 or (0xD0 <= marker <= 0xD7) or marker == 0xD8:
            continue
        if marker == 0xD9 or marker == 0xDA:  # EOI or SOS
            break

        if pos + 2 > n:
            break
        seg_len = struct.unpack_from(">H", data, pos)[0]
        if seg_len < 2 or pos + seg_len > n:
            break

        if marker in _JPEG_SOF_MARKERS:
            if seg_len < 7:
                break
            height, width = struct.unpack_from(">HH", data, pos + 3)
            return width, height

        pos += seg_len

    raise ImageError(415, "Could not read JPEG image dimensions.")


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ImageError(415, "Invalid PNG header.")
    width, height = struct.unpack_from(">II", data, 16)
    return width, height


def _webp_dimensions(data: bytes) -> tuple[int, int]:
    n = len(data)
    pos = 12  # skip RIFF + size + WEBP
    while pos + 8 <= n:
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        payload_start = pos + 8
        payload_end = payload_start + chunk_size
        if payload_end > n:
            break

        if chunk_id == b"VP8X" and chunk_size >= 10:
            w = 1 + int.from_bytes(data[payload_start + 4 : payload_start + 7], "little")
            h = 1 + int.from_bytes(data[payload_start + 7 : payload_start + 10], "little")
            return w, h

        if chunk_id == b"VP8 " and chunk_size >= 10:
            if data[payload_start + 3 : payload_start + 6] == b"\x9d\x01\x2a":
                w, h = struct.unpack_from("<HH", data, payload_start + 6)
                return w & 0x3FFF, h & 0x3FFF

        if chunk_id == b"VP8L" and chunk_size >= 5:
            if data[payload_start] == 0x2F:
                bits = struct.unpack_from("<I", data, payload_start + 1)[0]
                w = (bits & 0x3FFF) + 1
                h = ((bits >> 14) & 0x3FFF) + 1
                return w, h

        pos = payload_end + (chunk_size & 1)

    raise ImageError(415, "Could not read WebP image dimensions.")


def get_dimensions(data: bytes, fmt: str | None = None) -> tuple[int, int]:
    """Read (width, height) from image headers without full pixel decompression."""
    detected = fmt or detect_format(data)
    if detected == "jpeg":
        w, h = _jpeg_dimensions(data)
    elif detected == "png":
        w, h = _png_dimensions(data)
    elif detected == "webp":
        w, h = _webp_dimensions(data)
    else:  # pragma: no cover
        raise ImageError(415, "Unsupported image format.")

    if w <= 0 or h <= 0:
        raise ImageError(415, "Image has invalid dimensions.")
    return w, h


def _strip_jpeg_metadata(data: bytes) -> bytes:
    """Strip APP1..APP15 (except APP0 JFIF) and COM segments from a JPEG in RAM."""
    n = len(data)
    out = bytearray(b"\xff\xd8")
    pos = 2

    while pos < n:
        if data[pos] != 0xFF:
            # Unexpected non-marker data before SOS; abort gracefully
            break
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1

        if marker == 0xD8:
            continue
        if marker == 0xD9:
            out.extend(b"\xff\xd9")
            break
        if marker == 0x00 or marker == 0x01 or (0xD0 <= marker <= 0xD7):
            out.extend((0xFF, marker))
            continue

        if pos + 2 > n:
            break
        seg_len = struct.unpack_from(">H", data, pos)[0]
        if seg_len < 2 or pos + seg_len > n:
            break

        if marker == 0xDA:  # SOS: copy header + entropy-coded scan data
            out.extend((0xFF, marker))
            out.extend(data[pos : pos + seg_len])
            pos += seg_len
            scan_start = pos
            while pos < n:
                if data[pos] == 0xFF:
                    if pos + 1 >= n:
                        pos = n
                        break
                    nxt = data[pos + 1]
                    if nxt == 0x00 or (0xD0 <= nxt <= 0xD7) or nxt == 0xFF:
                        pos += 2 if nxt != 0xFF else 1
                        continue
                    # Next real marker reached (EOI or another scan/header)
                    break
                pos += 1
            out.extend(data[scan_start:pos])
            continue

        # Drop APP1 (EXIF/XMP), APP2..APP15 (incl. APP13 IPTC), and COM (0xFE)
        if (0xE1 <= marker <= 0xEF) or marker == 0xFE:
            pos += seg_len
            continue

        out.extend((0xFF, marker))
        out.extend(data[pos : pos + seg_len])
        pos += seg_len

    return bytes(out)


def _strip_png_metadata(data: bytes) -> bytes:
    """Keep critical PNG rendering chunks and drop eXIf/tEXt/iTXt/zTXt/tIME metadata."""
    keep_ancillary = frozenset({b"tRNS", b"sRGB", b"gAMA", b"cHRM", b"pHYs"})
    n = len(data)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    pos = 8

    while pos + 12 <= n:
        length = struct.unpack_from(">I", data, pos)[0]
        chunk_type = data[pos + 4 : pos + 8]
        chunk_end = pos + 12 + length
        if chunk_end > n:
            break

        is_critical = (chunk_type[0] & 0x20) == 0
        if is_critical or chunk_type in keep_ancillary:
            out.extend(data[pos:chunk_end])
        pos = chunk_end
        if chunk_type == b"IEND":
            break

    # Ensure IEND is present if input was valid
    if not out.endswith(b"IEND\xaeB`\x82"):
        raise ImageError(415, "Corrupt PNG image.")
    return bytes(out)


def _strip_webp_metadata(data: bytes) -> bytes:
    """Strip EXIF, XMP, and ICCP chunks from a WebP container in RAM."""
    n = len(data)
    chunks: list[tuple[bytes, bytes]] = []
    pos = 12
    drop_chunks = frozenset({b"EXIF", b"XMP ", b"ICCP"})

    while pos + 8 <= n:
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        payload_start = pos + 8
        payload_end = payload_start + chunk_size
        if payload_end > n:
            break
        payload = data[payload_start:payload_end]

        if chunk_id not in drop_chunks:
            if chunk_id == b"VP8X" and len(payload) >= 1:
                # Clear ICCP (0x20), EXIF (0x08), XMP (0x04) bits in flags byte
                flags = payload[0] & ~0x2C
                payload = bytes([flags]) + payload[1:]
            chunks.append((chunk_id, payload))

        pos = payload_end + (chunk_size & 1)

    body = bytearray(b"WEBP")
    for cid, payload in chunks:
        body.extend(cid)
        body.extend(struct.pack("<I", len(payload)))
        body.extend(payload)
        if len(payload) & 1:
            body.append(0)

    return b"RIFF" + struct.pack("<I", len(body)) + bytes(body)


def _strip_metadata_pure(data: bytes, fmt: str) -> bytes:
    if fmt == "jpeg":
        return _strip_jpeg_metadata(data)
    if fmt == "png":
        return _strip_png_metadata(data)
    if fmt == "webp":
        return _strip_webp_metadata(data)
    raise ImageError(415, "Unsupported image format.")  # pragma: no cover


def _prepare_with_pillow(data: bytes) -> bytes:
    assert Image is not None and ImageOps is not None
    try:
        with Image.open(io.BytesIO(data)) as img:
            w, h = img.size
            if w <= 0 or h <= 0:
                raise ImageError(415, "Image has invalid dimensions.")
            if w * h > MAX_IMAGE_PIXELS:
                raise ImageError(
                    413,
                    "Photo exceeds 20 million pixels. Retake or crop it closer.",
                )

            try:
                transposed = ImageOps.exif_transpose(img)
            except (SyntaxError, OSError, ValueError, struct.error, KeyError, TypeError):
                # Corrupt EXIF header should not block pixel decoding; metadata is stripped below.
                transposed = img
            if transposed.mode in ("RGBA", "LA") or (
                transposed.mode == "P" and "transparency" in transposed.info
            ):
                rgba = transposed.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            elif transposed.mode != "RGB":
                rgb = transposed.convert("RGB")
            else:
                rgb = transposed

            rw, rh = rgb.size
            long_side = max(rw, rh)
            if long_side > MAX_LONG_SIDE:
                scale = MAX_LONG_SIDE / float(long_side)
                new_size = (max(1, round(rw * scale)), max(1, round(rh * scale)))
                rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)

            out = io.BytesIO()
            # Clear Image.info (including any inherited JPEG COM comment) before re-encoding
            rgb.info.clear()
            rgb.save(out, format="JPEG", quality=85, optimize=True)
            return _strip_jpeg_metadata(out.getvalue())
    except ImageError:
        raise
    except DecompressionBombError as exc:
        raise ImageError(
            413,
            "Photo exceeds 20 million pixels. Retake or crop it closer.",
        ) from exc
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        struct.error,
        zlib.error,
        SyntaxError,
    ) as exc:
        raise ImageError(415, "Could not decode image file.") from exc


def prepare(data: bytes) -> bytes:
    """Validate an uploaded image in RAM, enforce limits, and strip metadata.

    Returns clean image bytes (JPEG when Pillow is available, or metadata-stripped
    bytes in the original validated format when running in zero-dependency mode).
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ImageError(415, "Invalid image payload.")

    raw = bytes(data)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ImageError(
            413,
            "Photo is over 8 MB. Please retake it closer or resize before uploading.",
        )

    fmt = detect_format(raw)
    w, h = get_dimensions(raw, fmt=fmt)
    if w * h > MAX_IMAGE_PIXELS:
        raise ImageError(
            413,
            "Photo exceeds 20 million pixels. Please retake or crop it closer.",
        )

    if Image is not None:
        return _prepare_with_pillow(raw)

    return _strip_metadata_pure(raw, fmt)
