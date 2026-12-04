# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Detección de la codificación de un ``.inp``.

EPANET para Windows guarda los archivos en la página de códigos del sistema
(en español, Windows-1252); otras herramientas los guardan en UTF-8 o en
Latin-1. Leer como UTF-8 con ``errors="ignore"`` (lo que hacía la plataforma
antes de F25) borraba en silencio las tildes y eñes de los identificadores:
``VÁLVULA_1`` quedaba ``VLVULA_1``. Aquí se decodifica sin perder nada:

1. BOM de UTF-8 o UTF-16 → esa codificación.
2. UTF-8 estricto válido → UTF-8 (un archivo solo ASCII se informa como tal).
3. Si no, Windows-1252 cuando aparecen bytes 0x80–0x9F que en esa página son
   caracteres (€, comillas tipográficas…), y Latin-1 en el resto. Para los
   bytes 0xA0–0xFF las dos coinciden, y el informe lo dice.
"""

from __future__ import annotations

from dataclasses import dataclass

UTF8 = "UTF-8"
UTF16 = "UTF-16"
WINDOWS_1252 = "Windows-1252"
LATIN_1 = "ISO-8859-1 (Latin-1)"


@dataclass(frozen=True)
class TextoDecodificado:
    """Texto del archivo y cómo se decodificó."""

    texto: str
    codificacion: str
    bom: bool
    detalle: str


def decodificar(contenido: bytes) -> TextoDecodificado:
    """Decodifica ``contenido`` sin perder caracteres (ver el docstring del módulo)."""
    if contenido.startswith(b"\xef\xbb\xbf"):
        return TextoDecodificado(contenido[3:].decode("utf-8"), UTF8, True, "UTF-8 con marca de orden de bytes (BOM)")
    if contenido.startswith((b"\xff\xfe", b"\xfe\xff")):
        return TextoDecodificado(contenido.decode("utf-16"), UTF16, True, "UTF-16 con marca de orden de bytes (BOM)")
    try:
        texto = contenido.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        if texto.isascii():
            return TextoDecodificado(texto, UTF8, False, "Solo caracteres ASCII (compatible con UTF-8)")
        return TextoDecodificado(texto, UTF8, False, "UTF-8")

    if any(0x80 <= b <= 0x9F for b in contenido):
        try:
            texto = contenido.decode("cp1252")
        except UnicodeDecodeError:
            # Bytes 0x81, 0x8D, 0x8F, 0x90 o 0x9D: no existen en Windows-1252.
            return TextoDecodificado(
                contenido.decode("latin-1"),
                LATIN_1,
                False,
                "Latin-1: el archivo tiene bytes de control (0x80–0x9F) que no son texto en Windows-1252",
            )
        return TextoDecodificado(texto, WINDOWS_1252, False, "Windows-1252 (EPANET para Windows en español)")
    return TextoDecodificado(
        contenido.decode("latin-1"),
        LATIN_1,
        False,
        "Latin-1 (en este archivo es idéntico a Windows-1252)",
    )


def es_ascii(texto: str) -> bool:
    """True si el texto no tiene caracteres fuera de ASCII."""
    return texto.isascii()
