"""Verificador de punta a punta de la cadena de registro_agente (spike REG).

Uso: python 14_verificar_cadena.py <dsn> [--ancla archivo.json] [--guardar-ancla archivo.json]

Por organización: secuencia sin huecos desde 1, hash_anterior = hash_fila de la fila previa
(génesis = 64 ceros), hash_fila recalculado EN PYTHON a partir de las columnas (sin confiar en
las funciones de la base) y comparado también con aq_registro_agente_hash(); cabeza coherente;
y, si se da, comparación con un ancla externa (secuencia y hash guardados fuera de la base).
Sale con código 1 si encuentra cualquier discrepancia.
"""
import hashlib
import json
import sys
from datetime import UTC
from decimal import Decimal

import psycopg

CERO = "0" * 64
COLUMNAS = ("organizacion_id", "secuencia", "ejecucion_id", "tipo_evento", "usuario_id", "cuenta_servicio_id",
            "pregunta_sha256", "herramienta", "version_herramienta", "clave_idempotencia", "entrada_sha256",
            "salida_sha256", "es_error", "configuracion_modelo", "reglas_version", "modelo_version_id",
            "aprobacion", "detalle", "creado_en")


def _jsonb_texto(v) -> str:
    """Reproduce la salida de jsonb::text de PostgreSQL (claves por longitud y luego por bytes)."""
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return "[" + ", ".join(_jsonb_texto(x) for x in v) + "]"
    if isinstance(v, dict):
        claves = sorted(v, key=lambda k: (len(k.encode()), k.encode()))
        return "{" + ", ".join(f"{json.dumps(k, ensure_ascii=False)}: {_jsonb_texto(v[k])}" for k in claves) + "}"
    raise TypeError(type(v))


def canon_python(fila: dict) -> str:
    d = dict(fila)
    d["ejecucion_id"] = str(d["ejecucion_id"])
    d["creado_en"] = d["creado_en"].astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return _jsonb_texto({k: d[k] for k in COLUMNAS})


def verificar(dsn: str, ancla: dict | None) -> tuple[bool, dict]:
    ok = True
    cabezas_vistas = {}
    with psycopg.connect(dsn) as conn, conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("SET TIME ZONE 'America/Bogota'")  # a propósito: el resultado no debe depender del TimeZone
        cur.execute("SELECT organizacion_id, secuencia, hash_fila FROM registro_agente_cabeza ORDER BY 1")
        cabezas = {r["organizacion_id"]: r for r in cur.fetchall()}
        cur.execute("SELECT DISTINCT organizacion_id FROM registro_agente ORDER BY 1")
        orgs = sorted({r["organizacion_id"] for r in cur.fetchall()} | set(cabezas))
        for org in orgs:
            previo, esperado, n, errores = CERO, 1, 0, []
            with conn.cursor(name=f"c{org}", row_factory=psycopg.rows.dict_row) as cs:
                cs.execute(
                    f"SELECT {', '.join(COLUMNAS)}, hash_anterior, hash_fila, aq_registro_agente_canon(r) AS canon_bd, "
                    "aq_registro_agente_hash(r) AS hash_bd FROM registro_agente r WHERE organizacion_id = %s "
                    "ORDER BY secuencia", (org,))
                for r in cs:
                    n += 1
                    canon = canon_python({k: r[k] for k in COLUMNAS})
                    h = hashlib.sha256(f"{r['hash_anterior']}|{canon}".encode()).hexdigest()
                    if r["secuencia"] != esperado:
                        errores.append(f"secuencia {r['secuencia']}: se esperaba {esperado} (fila borrada o insertada)")
                        esperado = r["secuencia"]
                    if r["hash_anterior"] != previo:
                        errores.append(f"secuencia {r['secuencia']}: hash_anterior no enlaza con la fila previa")
                    if canon != r["canon_bd"]:
                        errores.append(f"secuencia {r['secuencia']}: canon Python != canon BD (revise la función)")
                    if h != r["hash_fila"]:
                        errores.append(f"secuencia {r['secuencia']}: hash_fila no corresponde al contenido (fila alterada)")
                    if r["hash_bd"] != r["hash_fila"]:
                        errores.append(f"secuencia {r['secuencia']}: aq_registro_agente_hash() no coincide")
                    if ancla and str(org) in ancla and ancla[str(org)]["secuencia"] == r["secuencia"] \
                            and ancla[str(org)]["hash_fila"] != r["hash_fila"]:
                        errores.append(f"secuencia {r['secuencia']}: no coincide con el ancla externa (cadena reescrita)")
                    previo, esperado = r["hash_fila"], esperado + 1
            cab = cabezas.get(org)
            if cab is None or cab["secuencia"] != esperado - 1 or cab["hash_fila"] != previo:
                errores.append(f"cabeza {dict(cab) if cab else None} no coincide con la última fila "
                               f"(secuencia {esperado - 1}): ¿se borró la última fila?")
            if ancla and str(org) in ancla and ancla[str(org)]["secuencia"] > esperado - 1:
                errores.append(f"el ancla externa llega a {ancla[str(org)]['secuencia']} y la cadena solo a {esperado - 1}")
            cabezas_vistas[str(org)] = {"secuencia": esperado - 1, "hash_fila": previo}
            estado = "OK" if not errores else "ROTA"
            ok = ok and not errores
            print(f"organización {org}: {n} filas, cadena {estado}")
            for e in errores[:10]:
                print("   -", e)
    return ok, cabezas_vistas


if __name__ == "__main__":
    dsn = sys.argv[1]
    ancla = None
    if "--ancla" in sys.argv:
        ancla = json.load(open(sys.argv[sys.argv.index("--ancla") + 1]))
    ok, cabezas = verificar(dsn, ancla)
    if "--guardar-ancla" in sys.argv:
        json.dump(cabezas, open(sys.argv[sys.argv.index("--guardar-ancla") + 1], "w"))
    print("RESULTADO:", "cadena íntegra" if ok else "CADENA ROTA")
    sys.exit(0 if ok else 1)
