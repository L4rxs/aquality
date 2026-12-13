"""Spike E5: genera la carga SQL de los artículos de la Res. 0330 de 2017 desde
docs/normativa/RES_0330_2017_texto_literal.md (texto ya cotejado en el repositorio).

Uso: python gen_carga_res0330.py <ruta_md> <salida_sql>

Solo extrae lo que el archivo dice: artículo, título, página, estado frente a la
Res. 0799 de 2021 y el primer bloque citado (cortado antes de las notas de la
compilación). No inventa artículos: si un encabezado no se reconoce, falla.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ENC = re.compile(r"^## (Art\. [0-9]+A?)(, parágrafo)? — (.+?) \((págs?\. [^)]+)\)(?: — (.+))?$")
ENC_SIN_PAG = re.compile(r"^## (Art\. [0-9]+A?)(, parágrafo)? — (.+?) — (.+)$")
CORTES = ("Notas de Vigencia", "Doctrina Concordante", "Legislación Anterior")


def _estado(txt: str) -> tuple[str, str | None]:
    t = txt or ""
    m = re.search(r"MODIFICADO por el art\. ([0-9]+) de la Res\. 0799", t)
    if m:
        return "modificado", f"Art. {m.group(1)}"
    m = re.search(r"ADICIONADO por el art\. ([0-9]+) de la Res\. 0799", t)
    if m:
        return "adicionado", f"Art. {m.group(1)}"
    if "NO modificado" in t or "no figura como modificado" in t:
        return "original", None
    raise ValueError(f"Estado no reconocido: {txt!r}")


def _q(s: str | None) -> str:
    return "NULL" if s is None else "'" + s.replace("'", "''") + "'"


def articulos(md: str) -> list[dict]:
    lineas = md.splitlines()
    out: list[dict] = []
    i = 0
    while i < len(lineas):
        ln = lineas[i]
        if ln.startswith("## Art."):
            m = ENC.match(ln)
            if m:
                art, par, titulo, pag, est = m.groups()
            else:
                m2 = ENC_SIN_PAG.match(ln)
                if not m2:
                    raise ValueError(f"Encabezado no reconocido: {ln!r}")
                art, par, titulo, est = m2.groups()
                pag = None
                # 'Art. 58': la página viene en el estado "(texto vigente tomado de la 0799, pág. 81–82)"
                mp = re.search(r"\((texto vigente[^)]*)\)", est or "")
                pag = mp.group(1) if mp else None
            if est and est.startswith("artículo "):
                est = est[len("artículo ") :]
            estado, mod_art = _estado(est or "")
            codigo = art + (" par." if par else "")
            # primer bloque citado
            j = i + 1
            while j < len(lineas) and not lineas[j].startswith(">") and not lineas[j].startswith("## "):
                j += 1
            bloque: list[str] = []
            while j < len(lineas) and lineas[j].startswith(">"):
                t = lineas[j][1:].lstrip(" ")
                if t.strip() in CORTES:
                    break
                bloque.append(t.replace("\\>", ">").replace("\\<", "<"))
                j += 1
            texto = "\n".join(bloque).strip()
            out.append(
                {
                    "articulo": codigo,
                    "titulo": titulo.strip(),
                    "pagina": pag,
                    "estado": estado,
                    "mod_art": mod_art,
                    "texto": texto or None,
                    "ancla": codigo.lower().replace(". ", "-").replace(".", "").replace(" ", "-"),
                }
            )
        i += 1
    return out


def main() -> None:
    ruta_md, salida = Path(sys.argv[1]), Path(sys.argv[2])
    crudo = ruta_md.read_bytes()
    sha = hashlib.sha256(crudo).hexdigest()
    arts = articulos(crudo.decode("utf-8"))
    ref = "docs/normativa/RES_0330_2017_texto_literal.md"
    filas = []
    for a in arts:
        mod_norma = "(SELECT id FROM normas WHERE codigo = 'MVCT-RES-0799-2021')" if a["mod_art"] else "NULL"
        filas.append(
            "((SELECT id FROM normas WHERE codigo = 'MVCT-RES-0330-2017'), "
            f"{_q(a['articulo'])}, 1, {_q(a['titulo'])}, {_q(a['estado'])}, {mod_norma}, {_q(a['mod_art'])}, "
            f"{_q(a['texto'])}, {_q(ref + '#' + a['ancla'])}, {_q(sha)}, {_q(a['pagina'])}, "
            "'Extracto literal del repositorio (puede estar recortado con […]); pendiente de cotejo en la instalación.')"
        )
    sql = (
        f"-- Generado por gen_carga_res0330.py desde {ref} (SHA-256 {sha}). No editar a mano.\n"
        "INSERT INTO normas_articulos (norma_id, articulo, version, titulo, estado, modificado_por_norma,\n"
        "    modificado_por_articulo, texto_extracto, texto_ref, texto_ref_sha256, pagina_fuente, nota) VALUES\n"
        + ",\n".join(filas)
        + ";\n"
    )
    salida.write_text(sql, encoding="utf-8")
    for a in arts:
        n = len(a["texto"] or "")
        print(f"{a['articulo']:<14} {a['estado']:<11} mod={a['mod_art'] or '-':<7} pag={a['pagina']!s:<40} chars={n}")
    print(f"total={len(arts)} sha256_md={sha}")


if __name__ == "__main__":
    main()
