# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Detection of the encoding of an ``.inp``.

EPANET for Windows saves files in the system's code page (Windows-1252 in Spanish); other
tools save them in UTF-8 or Latin-1. Reading as UTF-8 with ``errors="ignore"`` (what the
platform did before F25) silently deleted the accents and eñes of the identifiers:
``VÁLVULA_1`` became ``VLVULA_1``. Here it is decoded without losing anything:

1. UTF-8 or UTF-16 BOM → that encoding.
2. Valid strict UTF-8 → UTF-8 (an ASCII-only file is reported as such).
3. Otherwise, Windows-1252 when there are bytes 0x80–0x9F that are characters in that page
   (€, typographic quotes…), and Latin-1 for the rest. For bytes 0xA0–0xFF both agree, and
   the report says so.
"""

from __future__ import annotations

from dataclasses import dataclass

UTF8 = "UTF-8"
UTF16 = "UTF-16"
WINDOWS_1252 = "Windows-1252"
LATIN_1 = "ISO-8859-1 (Latin-1)"


@dataclass(frozen=True)
class DecodedText:
    """Text of the file and how it was decoded."""

    text_value: str
    encoding: str
    byte_order_mark: bool
    detail: str


def decode(content: bytes) -> DecodedText:
    """Decodes ``content`` without losing characters (see the module's docstring)."""
    if content.startswith(b"\xef\xbb\xbf"):
        return DecodedText(content[3:].decode("utf-8"), UTF8, True, "UTF-8 con marca de orden de bytes (BOM)")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return DecodedText(content.decode("utf-16"), UTF16, True, "UTF-16 con marca de orden de bytes (BOM)")
    try:
        text_value = content.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        if text_value.isascii():
            return DecodedText(text_value, UTF8, False, "Solo caracteres ASCII (compatible con UTF-8)")
        return DecodedText(text_value, UTF8, False, "UTF-8")

    if any(0x80 <= b <= 0x9F for b in content):
        try:
            text_value = content.decode("cp1252")
        except UnicodeDecodeError:
            # Bytes 0x81, 0x8D, 0x8F, 0x90 or 0x9D: they do not exist in Windows-1252.
            return DecodedText(
                content.decode("latin-1"),
                LATIN_1,
                False,
                "Latin-1: el archivo tiene bytes de control (0x80–0x9F) que no son texto en Windows-1252",
            )
        return DecodedText(text_value, WINDOWS_1252, False, "Windows-1252 (EPANET para Windows en español)")
    return DecodedText(
        content.decode("latin-1"),
        LATIN_1,
        False,
        "Latin-1 (en este archivo es idéntico a Windows-1252)",
    )


def is_ascii(text_value: str) -> bool:
    """True if the text has no characters outside ASCII."""
    return text_value.isascii()
