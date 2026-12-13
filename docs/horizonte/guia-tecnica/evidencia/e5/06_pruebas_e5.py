"""Spike E5: pruebas de las migraciones 9001–9003 contra PostgreSQL 18 + PostGIS 3.6.

Comprueba con el rol aquality_rls (mismo mecanismo que api.core.rls: set_config local a la
transacción) que:
- un borrador del asistente NO puede volverse oficial sin que se firme el documento donde se
  incorporó (ni por UPDATE directo, ni como dueño del esquema, ni con otra huella);
- incorporar y aprobar exigen la persona del contexto y la marca de reautenticación;
- el registro normativo es inmutable, solo lo escriben personas y marca reglas por revisar;
- las órdenes nacen 'registrada', con reautenticación, y su registro no cambia;
- una alerta se cierra con motivo por una persona y no cambia más;
- la RLS aísla borradores entre organizaciones.

Uso: DATABASE_URL=... python pruebas_e5.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid

import psycopg

URL = os.environ["DATABASE_URL"]
RESULTADOS: list[tuple[str, bool, str]] = []


def sha(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def conectar():
    return psycopg.connect(URL, autocommit=False)


AGENTE = str(uuid.uuid4())  # id de una ejecución del asistente (G-ORQ)


def contexto(cur, org=None, usuario=None, reaut=None, cuenta=None, agente=None):
    """Igual que api.core.rls: rol aquality_rls y GUC locales a la transacción.

    agente: la tarea del asistente corre con el contexto de quien la pidió (core.tareas copia
    organizacion_id y usuario_id) y además fija app.agente_ejecucion (propuesta E5 para G-ORQ).
    """
    cur.execute(
        "SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', %s, true), "
        "set_config('app.usuario_id', %s, true), set_config('app.reautenticacion', %s, true), "
        "set_config('app.cuenta_servicio_id', %s, true), set_config('app.agente_ejecucion', %s, true)",
        (
            str(org) if org else "",
            str(usuario) if usuario else "",
            f"{reaut}:2026-12-12T22:00:00Z" if reaut else "",
            str(cuenta) if cuenta else "",
            agente or "",
        ),
    )


def caso(nombre: str, debe_fallar: bool, fn, contiene: str | None = None):
    with conectar() as c:
        try:
            with c.cursor() as cur:
                r = fn(cur)
            if debe_fallar:
                RESULTADOS.append((nombre, False, f"NO falló (resultado {r!r})"))
                c.rollback()
            else:
                c.commit()
                RESULTADOS.append((nombre, True, f"ok {r!r}" if r is not None else "ok"))
            return r
        except psycopg.Error as e:
            c.rollback()
            msg = (e.diag.message_primary or str(e)).split("\n")[0]
            ok = debe_fallar and (contiene is None or contiene in msg)
            RESULTADOS.append((nombre, ok, f"{type(e).__name__}: {msg}"))
            return None


def sistema(sql: str, params=None):
    with conectar() as c, c.cursor() as cur:
        cur.execute(sql, params)
        r = cur.fetchone() if cur.description else None
        c.commit()
        return r


# ───────────────────────────── datos de prueba (sintéticos) ─────────────────────────────
def preparar():
    sistema("INSERT INTO organizaciones (id, codigo, nombre) VALUES (2, 'org-dos', 'Organización dos (prueba)') ON CONFLICT DO NOTHING")
    sistema("SELECT setval('organizaciones_id_seq', 2)")
    h = "$2b$12$" + "x" * 53  # hash ficticio (no se usa para iniciar sesión)
    ids = {}
    for u, org, rol in (("e5_ing1", 1, 3), ("e5_ing2", 1, 3), ("e5_otro", 2, 3)):
        ids[u] = sistema(
            "INSERT INTO usuarios (rol_id, username, email, hashed_password, organizacion_id) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (username) DO UPDATE SET organizacion_id = EXCLUDED.organizacion_id RETURNING id",
            (rol, u, f"{u}@prueba.invalid", h, org),
        )[0]
    ids["proyecto"] = sistema(
        "INSERT INTO auditoria_proyectos (nombre, tipo, archivo_nombre, archivo_sha256, archivo_ruta, crs_origen, "
        "crs_detectado, diagnostico, geojson_red, organizacion_id, red_objetivo_id) VALUES "
        "('Proyecto sintético E5', 'ampliacion', 'p.inp', repeat('a',64), 'x', 'EPSG:9377', true, '{}', '{}', 1, 1) RETURNING id"
    )[0]
    for k in ("corrida1", "corrida2"):
        ids[k] = sistema(
            "INSERT INTO auditoria_corridas (project_id, estado, organizacion_id, veredicto, huella_sha256) "
            "VALUES (%s, 'completado', 1, 'APROBADO_CON_OBSERVACIONES', repeat('b',64)) RETURNING id",
            (ids["proyecto"],),
        )[0]
    for k, corrida in (("doc1", "corrida1"), ("doc2", "corrida2")):
        ids[k] = sistema(
            "INSERT INTO documentos_firmados (tipo, referencia_id, titulo, huella_contenido, datos_render, pdf_base_ruta, "
            "pdf_base_sha256, reglas_version, organizacion_id) VALUES ('dictamen_auditoria', %s, 'Dictamen sintético', "
            "repeat('b',64), '{}', 'obj://x', repeat('c',64), 'R-000000000001', 1) RETURNING id",
            (ids[corrida],),
        )[0]
    ids["alerta"] = sistema(
        "INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen, organizacion_id, detalle) VALUES "
        "(1, 'presion_baja', 'critical', 'Alerta sintética E5', 'simulacion', 1, '{\"serie\":\"sintetica\"}') RETURNING id"
    )[0]
    return ids


def borrador_dictamen(corrida: int, solicitado: int, ok: bool = True, estado: str = "borrador"):
    contenido = {"secciones": [{"titulo": "Resumen", "texto": "Texto del asistente (sintético)."}]}
    citas = {
        "reglas_version": "R-000000000001",
        "huella_corrida": "b" * 64,
        "salidas": [{"registro_agente_id": 1, "herramienta": "auditar_proyecto", "version": "1.0.0", "hash_salida": "d" * 64}],
    }
    return (
        "INSERT INTO borradores_agente (tipo, estado, contenido, contenido_sha256, citas, reglas_version, verificacion, "
        "ejecucion_agente, solicitado_por, corrida_id) VALUES ('dictamen_auditoria', %s, %s, %s, %s, 'R-000000000001', %s, %s, %s, %s) "
        "RETURNING id",
        (
            estado,
            json.dumps(contenido),
            sha(contenido),
            json.dumps(citas),
            json.dumps({"ok": ok, "cifras": 3, "cifras_trazadas": 3 if ok else 2}),
            str(uuid.uuid4()),
            solicitado,
            corrida,
        ),
    )


def main():
    ids = preparar()
    ing1, ing2, otro = ids["e5_ing1"], ids["e5_ing2"], ids["e5_otro"]

    # ── Borradores: creación ──
    def crear(cur):
        contexto(cur, org=1, usuario=ing1, agente=AGENTE)  # el worker del asistente hereda el contexto de quien pidió
        cur.execute(*borrador_dictamen(ids["corrida1"], ing1))
        return cur.fetchone()[0]

    b1 = caso("01 el asistente crea un borrador (contexto de quien pidió + app.agente_ejecucion)", False, crear)
    caso("02 la revisión 1 queda con autor 'agente'", False,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("SELECT autor FROM borradores_agente_revisiones WHERE borrador_id=%s AND version=1", (b1,)),
                      cur.fetchone()[0])[-1])

    def crear_oficial(cur):
        contexto(cur, org=1, usuario=ing1)
        cur.execute(*borrador_dictamen(ids["corrida1"], ing1, estado="oficial"))
    caso("03 no se inserta un borrador ya 'oficial'", True, crear_oficial)

    def crear_ok_falso(cur):
        contexto(cur, org=1, usuario=ing1)
        cur.execute(*borrador_dictamen(ids["corrida1"], ing1, ok=False))
    caso("04 un borrador con cifras sin trazar no nace como 'borrador'", True, crear_ok_falso, "ck_ba_verificacion")

    def crear_rechazado(cur):
        contexto(cur, org=1, usuario=ing1)
        cur.execute(*borrador_dictamen(ids["corrida1"], ing1, ok=False, estado="rechazado_verificacion"))
        return cur.fetchone()[0]
    brech = caso("05 queda como 'rechazado_verificacion'", False, crear_rechazado)
    caso("06 un rechazado no se puede editar ni aprobar", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE borradores_agente SET contenido='{}', version=version+1 WHERE id=%s", (brech,))))

    def sin_citas(cur):
        contexto(cur, org=1, usuario=ing1)
        q, p = borrador_dictamen(ids["corrida1"], ing1)
        p = list(p)
        p[3] = json.dumps({"reglas_version": "R-000000000001", "salidas": []})
        cur.execute(q, p)
    caso("07 un borrador sin salidas de herramientas citadas se rechaza", True, sin_citas, "ck_ba_citas")

    # ── Camino prohibido: oficial sin firma ──
    caso("08 UPDATE directo borrador → oficial (persona)", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1, reaut=ing1),
                      cur.execute("UPDATE borradores_agente SET estado='oficial', oficial_en=now() WHERE id=%s", (b1,))),
         "borrador_sin_firma")
    caso("09 UPDATE directo borrador → oficial (dueño del esquema, sin RLS)", True,
         lambda cur: cur.execute("UPDATE borradores_agente SET estado='oficial', oficial_en=now() WHERE id=%s", (b1,)),
         "borrador_sin_firma")

    # ── Edición de una persona ──
    def editar(cur, cuenta=None, agente=None):
        contexto(cur, org=1, usuario=ing1, cuenta=cuenta, agente=agente)
        nuevo = {"secciones": [{"titulo": "Resumen", "texto": "Texto revisado por la persona."}]}
        cur.execute("UPDATE borradores_agente SET contenido=%s, contenido_sha256=%s, version=version+1, actualizado_en=now() "
                    "WHERE id=%s RETURNING version", (json.dumps(nuevo), sha(nuevo), b1))
        return cur.fetchone()[0]
    caso("10 una cuenta de servicio no edita el borrador", True, lambda cur: editar(cur, cuenta=7), "borrador_edicion")
    caso("10b el asistente (con el contexto de la persona) no edita el borrador", True,
         lambda cur: editar(cur, agente=AGENTE), "borrador_edicion")
    caso("11 la persona edita: versión 2", False, editar)
    caso("12 la revisión 2 queda con autor 'persona' y su usuario", False,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("SELECT autor, autor_usuario_id = %s FROM borradores_agente_revisiones WHERE borrador_id=%s AND version=2", (ing1, b1)),
                      cur.fetchone())[-1])

    # ── Incorporar al dictamen pendiente ──
    h1 = sha({"huella_original": "b" * 64, "memoria_asistida": {"borrador": b1, "version": 2}})

    def incorporar(cur, usuario=ing1, reaut=ing1, decidido=ing1, cuenta=None, huella=h1, doc="doc1", agente=None):
        contexto(cur, org=1, usuario=usuario, reaut=reaut, cuenta=cuenta, agente=agente)
        # Mismo patrón que auditoria.excepcion.emitir: el pendiente se regenera con el texto incorporado
        cur.execute("UPDATE documentos_firmados SET huella_contenido=%s, datos_render=jsonb_build_object('memoria_asistida', %s::int) "
                    "WHERE id=%s AND estado='pendiente_firma'", (huella, b1, ids[doc]))
        cur.execute("UPDATE borradores_agente SET estado='incorporado', documento_firmado_id=%s, huella_incorporada=%s, "
                    "decidido_por=%s, decidido_en=now(), reautenticado_en=now() WHERE id=%s RETURNING estado",
                    (ids[doc], huella, decidido, b1))
        return cur.fetchone()[0]
    caso("13 incorporar sin reautenticación", True, lambda cur: incorporar(cur, reaut=None), "borrador_sin_reautenticacion")
    caso("14 incorporar con decidido_por distinto de la persona del contexto", True,
         lambda cur: incorporar(cur, decidido=ing2), "borrador_decision")
    caso("15 incorporar con cuenta de servicio", True, lambda cur: incorporar(cur, cuenta=7), "borrador_decision")
    caso("15b incorporar desde una ejecución del asistente (aun con la marca de reautenticación)", True,
         lambda cur: incorporar(cur, agente=AGENTE), "borrador_decision")
    caso("16 incorporar con la reautenticación de otra persona", True,
         lambda cur: incorporar(cur, reaut=ing2), "borrador_sin_reautenticacion")
    caso("17 incorporar en el dictamen de otra corrida", True, lambda cur: incorporar(cur, doc="doc2"), "borrador_incorporacion")
    caso("18 incorporar (persona + reautenticación)", False, incorporar)
    caso("19 incorporado → oficial sin firmar el documento", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1, reaut=ing1),
                      cur.execute("UPDATE borradores_agente SET estado='oficial', oficial_en=now() WHERE id=%s", (b1,))),
         "borrador_sin_firma")
    caso("20 incorporado no se vuelve a editar", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE borradores_agente SET contenido='{}', version=version+1 WHERE id=%s", (b1,))))

    # ── Aislamiento ──
    caso("21 otra organización no ve el borrador", False,
         lambda cur: (contexto(cur, org=2, usuario=otro),
                      cur.execute("SELECT count(*) FROM borradores_agente WHERE id=%s", (b1,)), cur.fetchone()[0])[-1])
    caso("22 otra organización no lo descarta (0 filas)", False,
         lambda cur: (contexto(cur, org=2, usuario=otro),
                      cur.execute("UPDATE borradores_agente SET estado='descartado', decidido_por=%s, motivo_descarte='prueba de aislamiento' "
                                  "WHERE id=%s", (otro, b1)), cur.rowcount)[-1])

    # ── Firma (lo que hace api.services.firma.firmar tras reautenticar) ──
    def firmar(cur, doc="doc1"):
        contexto(cur, org=1, usuario=ing1, reaut=ing1)
        cur.execute(
            "UPDATE documentos_firmados SET estado='firmado', firmante_id=%s, perfil_id=NULL, firmante='{}', declaracion='d', "
            "aval_reglas='{}', firma_tipo='electronica', huella_firma=%s, pdf_firmado_ruta='obj://f', pdf_firmado_sha256=repeat('e',64), "
            "firmado_en=now() WHERE id=%s", (ing1, uuid.uuid4().hex + uuid.uuid4().hex, ids[doc]))
    # perfil_id es NOT NULL en ck_doc_firmado_completo: se prueba primero que la base exige la firma completa
    caso("23 la base rechaza un 'firmado' incompleto (sin perfil)", True, firmar, "ck_doc_firmado_completo")
    sistema("""INSERT INTO perfiles_profesionales (usuario_id, nombre_completo, profesion, matricula, matricula_expedida,
               consentimiento_en, finalidad_version, estado, organizacion_id)
               VALUES (%s, 'Ingeniera ficticia', 'Ingeniería civil', 'PRUEBA-E5-FICT', '2020-01-01', now(), 'v1', 'pendiente_validacion', 1)
               ON CONFLICT DO NOTHING""", (ing1,))
    perfil = sistema("SELECT id FROM perfiles_profesionales WHERE usuario_id=%s", (ing1,))[0]

    def firmar_ok(cur, doc="doc1", reaut=ing1, agente=None, usuario=ing1):
        # firma.firmar llama a reautenticar(); con el cambio propuesto, reautenticar fija app.reautenticacion
        contexto(cur, org=1, usuario=usuario, reaut=reaut, agente=agente)
        cur.execute(
            "UPDATE documentos_firmados SET estado='firmado', firmante_id=%s, perfil_id=%s, firmante='{}', declaracion='d', "
            "aval_reglas='{}', firma_tipo='electronica', huella_firma=%s, pdf_firmado_ruta='obj://f', pdf_firmado_sha256=repeat('e',64), "
            "firmado_en=now() WHERE id=%s", (ing1, perfil, uuid.uuid4().hex + uuid.uuid4().hex, ids[doc]))
        cur.execute("SELECT estado, oficial_en IS NOT NULL FROM borradores_agente WHERE documento_firmado_id=%s", (ids[doc],))
        return cur.fetchall()
    caso("23b pasar el documento a 'firmado' sin reautenticación", True, lambda cur: firmar_ok(cur, reaut=None),
         "firma_sin_reautenticacion")
    caso("23c el asistente no firma (aun con la marca de reautenticación)", True, lambda cur: firmar_ok(cur, agente=AGENTE),
         "firma_sin_reautenticacion")
    caso("23d otra persona no firma a nombre del firmante", True, lambda cur: firmar_ok(cur, usuario=ing2, reaut=ing2),
         "firma_sin_reautenticacion")
    caso("24 al firmar el documento, el borrador incorporado pasa solo a 'oficial'", False, firmar_ok)
    caso("25 un borrador oficial es inmutable (descartar)", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE borradores_agente SET estado='descartado', motivo_descarte='intento posterior', decidido_por=%s WHERE id=%s", (ing1, b1))),
         "borrador_inmutable")
    caso("26 un borrador no se borra", True,
         lambda cur: cur.execute("DELETE FROM borradores_agente WHERE id=%s", (b1,)), "borrador_inmutable")
    caso("27 una revisión de borrador no se modifica", True,
         lambda cur: cur.execute("UPDATE borradores_agente_revisiones SET contenido='{}' WHERE borrador_id=%s", (b1,)),
         "revision_inmutable")

    # ── Huella cambiada tras incorporar (p. ej. excepción posterior): no se vuelve oficial ──
    def crear2(cur):
        contexto(cur, org=1, usuario=ing1)
        cur.execute(*borrador_dictamen(ids["corrida2"], ing1))
        return cur.fetchone()[0]
    b2 = caso("28 segundo borrador", False, crear2)
    h2 = "f" * 64

    def incorporar2(cur):
        contexto(cur, org=1, usuario=ing1, reaut=ing1)
        cur.execute("UPDATE documentos_firmados SET huella_contenido=%s WHERE id=%s", (h2, ids["doc2"]))
        cur.execute("UPDATE borradores_agente SET estado='incorporado', documento_firmado_id=%s, huella_incorporada=%s, "
                    "decidido_por=%s, decidido_en=now(), reautenticado_en=now() WHERE id=%s", (ids["doc2"], h2, ing1, b2))
    caso("29 incorporar el segundo borrador", False, incorporar2)
    caso("30 el pendiente cambia de contenido después de incorporar", False,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE documentos_firmados SET huella_contenido=repeat('9',64) WHERE id=%s", (ids["doc2"],)), cur.rowcount)[-1])
    caso("31 se firma el documento con otra huella: el borrador NO pasa a oficial", False,
         lambda cur: firmar_ok(cur, doc="doc2"))

    # ── Registro normativo ──
    def nueva_version_norma(cur, usuario=None, cuenta=None, agente=None):
        contexto(cur, org=1, usuario=usuario, cuenta=cuenta, agente=agente)
        cur.execute("""INSERT INTO normas_articulos (norma_id, articulo, version, titulo, estado, nota)
                       SELECT norma_id, articulo, 2, titulo, 'por_verificar', 'Versión de prueba (sintética)'
                         FROM normas_articulos WHERE articulo='Art. 61' AND version=1 RETURNING id""")
        return cur.fetchone()[0]
    caso("32 registro normativo: sin persona en el contexto no se escribe", True, nueva_version_norma, "solo_personas")
    caso("33 registro normativo: una cuenta de servicio no escribe", True,
         lambda cur: nueva_version_norma(cur, usuario=ing1, cuenta=7), "solo_personas")
    caso("33b registro normativo: el asistente no escribe (P-44)", True,
         lambda cur: nueva_version_norma(cur, usuario=ing1, agente=AGENTE), "solo_personas")
    caso("34 registro normativo: la persona agrega una versión del art. 61", False,
         lambda cur: nueva_version_norma(cur, usuario=ing1))
    caso("35 registro normativo: UPDATE rechazado", True,
         lambda cur: cur.execute("UPDATE normas SET titulo='x' WHERE codigo='MVCT-RES-0330-2017'"), "registro_normativo_inmutable")
    caso("36 registro normativo: DELETE rechazado", True,
         lambda cur: cur.execute("DELETE FROM normas_versiones WHERE version=1"), "registro_normativo_inmutable")
    caso("37 P-44: las reglas del art. 61 quedan 'por revisar' (no cambian)", False,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("SELECT regla_codigo, motivo FROM reglas_por_revisar ORDER BY 1"), cur.fetchall())[-1])
    caso("37b una persona cambia la regla P_MAX_EST (versión+1): queda 'regla_cambio'", False,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE auditoria_reglas SET version=version+1, nota=coalesce(nota,'')||' [prueba E5]' WHERE codigo='P_MAX_EST'"),
                      cur.execute("SELECT motivo FROM reglas_por_revisar WHERE regla_codigo='P_MAX_EST'"), cur.fetchone())[-1])

    # Actualización normativa propuesta por el asistente (A2) y aprobada por una persona reautenticada
    def borrador_normativo(cur):
        contexto(cur, org=1, usuario=ing1)
        cur.execute("SELECT id FROM normas WHERE codigo='MVCT-RES-0330-2017'")
        nid = cur.fetchone()[0]
        contenido = {"propuesta": "nueva versión de vigencia (sintética, para prueba)"}
        cur.execute("INSERT INTO borradores_agente (tipo, norma_id, contenido, contenido_sha256, citas, verificacion, ejecucion_agente, "
                    "solicitado_por) VALUES ('actualizacion_normativa', %s, %s, %s, %s, '{\"ok\": true}', %s, %s) RETURNING id",
                    (nid, json.dumps(contenido), sha(contenido),
                     json.dumps({"salidas": [{"registro_agente_id": 3, "herramienta": "consultar_norma", "version": "1.0.0", "hash_salida": "c" * 64}]}),
                     str(uuid.uuid4()), ing1))
        return nid, cur.fetchone()[0]
    nb = caso("37c borrador de actualización normativa", False, borrador_normativo)
    nid, bn = nb if nb else (None, None)

    def aprobar_normativa(cur, reaut=ing1):
        contexto(cur, org=1, usuario=ing1, reaut=reaut)
        cur.execute("INSERT INTO normas_versiones (norma_id, version, estado_vigencia, estado_verificacion, nota, borrador_id) "
                    "VALUES (%s, 2, 'suspendida', 'no_verificado', 'Estado ficticio para la prueba; no es un hecho', %s) RETURNING id", (nid, bn))
        vid = cur.fetchone()[0]
        cur.execute("UPDATE borradores_agente SET estado='aprobado', norma_version_id=%s, decidido_por=%s, decidido_en=now(), "
                    "reautenticado_en=now() WHERE id=%s", (vid, ing1, bn))
        cur.execute("SELECT motivo, count(*) FROM reglas_por_revisar GROUP BY 1 ORDER BY 1")
        return cur.fetchall()
    caso("37d aprobar la actualización normativa sin reautenticación", True, lambda cur: aprobar_normativa(cur, reaut=None),
         "borrador_sin_reautenticacion")
    caso("37e aprobada con reautenticación: todas las reglas de la norma quedan 'norma_no_vigente'", False, aprobar_normativa)

    caso("38 una cuenta de servicio no cambia auditoria_reglas", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1, cuenta=7),
                      cur.execute("UPDATE auditoria_reglas SET nota='x' WHERE codigo='P_MAX_EST'")), "solo_personas")
    caso("39 sin persona en el contexto tampoco", True,
         lambda cur: (contexto(cur, org=1),
                      cur.execute("UPDATE auditoria_reglas SET nota='x' WHERE codigo='P_MAX_EST'")), "solo_personas")

    # ── Órdenes de trabajo ──
    def borrador_orden(cur):
        contexto(cur, org=1, usuario=ing1)
        contenido = {"titulo": "Revisar presión baja en el nudo J-1 (sintético)", "prioridad": "alta"}
        cur.execute(
            "INSERT INTO borradores_agente (tipo, red_id, alerta_id, contenido, contenido_sha256, citas, verificacion, "
            "ejecucion_agente, solicitado_por) VALUES ('orden_trabajo', 1, %s, %s, %s, %s, '{\"ok\": true}', %s, %s) RETURNING id",
            (ids["alerta"], json.dumps(contenido), sha(contenido),
             json.dumps({"salidas": [{"registro_agente_id": 2, "herramienta": "series_telemetria", "version": "1.0.0", "hash_salida": "a" * 64}]}),
             str(uuid.uuid4()), ing1))
        return cur.fetchone()[0]
    bo = caso("40 borrador de orden desde una alerta", False, borrador_orden)

    def registrar_orden(cur, reaut=ing1, estado="registrada", cuenta=None, agente=None):
        contexto(cur, org=1, usuario=ing1, reaut=reaut, cuenta=cuenta, agente=agente)
        cur.execute("INSERT INTO ordenes (red_id, alerta_id, titulo, prioridad, estado, borrador_id, evidencia, registrada_por, "
                    "reautenticado_en) VALUES (1, %s, 'Revisar presión baja (sintético)', 'alta', %s, %s, '{\"serie\":\"sintetica\"}', %s, now()) "
                    "RETURNING id, estado", (ids["alerta"], estado, bo, ing1))
        oid, est = cur.fetchone()
        cur.execute("UPDATE borradores_agente SET estado='aprobado', orden_id=%s, decidido_por=%s, decidido_en=now(), "
                    "reautenticado_en=now() WHERE id=%s", (oid, ing1, bo))
        return oid, est
    caso("41 registrar la orden sin reautenticación", True, lambda cur: registrar_orden(cur, reaut=None), "orden_registro")
    caso("42 una orden no nace 'ejecutado' (la rechaza el disparador antes que el CHECK)", True, lambda cur: registrar_orden(cur, estado="ejecutado"))
    caso("43 una cuenta de servicio no registra órdenes", True, lambda cur: registrar_orden(cur, cuenta=7), "orden_registro")
    caso("43b el asistente no registra órdenes (R-AUT-04)", True, lambda cur: registrar_orden(cur, agente=AGENTE), "orden_registro")
    orden = caso("44 la persona reautenticada registra la orden (estado 'registrada') y aprueba el borrador", False, registrar_orden)
    oid = orden[0] if orden else None
    caso("45 lo registrado de una orden no cambia", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE ordenes SET titulo='otro' WHERE id=%s", (oid,))), "orden_inmutable")
    caso("46 registrada → completada directo no es válido", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE ordenes SET estado='completada', completed_at=now() WHERE id=%s", (oid,))))
    caso("47 cancelar sin motivo", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE ordenes SET estado='cancelada', cancelada_por=%s WHERE id=%s", (ing1, oid))),
         "ck_ordenes_cancelada")
    caso("48 la orden no se borra", True, lambda cur: cur.execute("DELETE FROM ordenes WHERE id=%s", (oid,)), "orden_inmutable")

    # ── Alertas: cierre con motivo ──
    def cerrar(cur, motivo="Revisada en campo: válvula parcialmente cerrada", usuario=ing1, por=ing1, cuenta=None, agente=None):
        contexto(cur, org=1, usuario=usuario, cuenta=cuenta, agente=agente)
        cur.execute("UPDATE alertas SET cierre='descartada', motivo_cierre=%s, cerrada_por=%s, cerrada_en=now(), activa=false "
                    "WHERE id=%s", (motivo, por, ids["alerta"]))
        return cur.rowcount
    caso("49 cerrar una alerta sin motivo", True, lambda cur: cerrar(cur, motivo="x"), "ck_alertas_cierre")
    caso("50 una cuenta de servicio no cierra alertas", True, lambda cur: cerrar(cur, cuenta=7), "alerta_cierre")
    caso("50b el asistente no cierra alertas (R-AUT-01, A3)", True, lambda cur: cerrar(cur, agente=AGENTE), "alerta_cierre")
    caso("51 la persona cierra la alerta con motivo", False, cerrar)
    caso("52 una alerta cerrada no cambia", True,
         lambda cur: (contexto(cur, org=1, usuario=ing1),
                      cur.execute("UPDATE alertas SET descripcion='otra' WHERE id=%s", (ids["alerta"],))), "alerta_cerrada")
    caso("53 la desactivación automática del simulador no toca alertas cerradas", False,
         lambda cur: (cur.execute("UPDATE alertas SET activa = FALSE WHERE red_id = 1 AND activa = TRUE AND origen = 'simulacion' "
                                  "AND tipo IN ('presion_baja', 'presion_alta')"), cur.rowcount)[-1])

    # ── Inmutabilidad frente a TRUNCATE (dueño del esquema) y permisos tras aq_otorgar_rls() (G-E0-21) ──
    for t in ("reglas_articulos", "borradores_agente_revisiones", "normas CASCADE", "borradores_agente CASCADE",
              "ordenes CASCADE"):
        caso(f"54 TRUNCATE {t} como dueño del esquema", True, lambda cur, t=t: cur.execute(f"TRUNCATE {t}"), "inmutable")

    def privilegios():
        with conectar() as c, c.cursor() as cur:
            cur.execute("SELECT aq_otorgar_rls()")  # lo mismo que hace preparar_rls en cada arranque
            c.commit()
            cur.execute("""SELECT t, p, has_table_privilege('aquality_rls', t, p)
                             FROM unnest(ARRAY['normas','normas_versiones','normas_articulos','reglas_articulos',
                                               'borradores_agente','borradores_agente_revisiones','ordenes']) t,
                                  unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE']) p ORDER BY 1, 2""")
            return cur.fetchall()
    esperado = {("borradores_agente", "UPDATE"), ("ordenes", "UPDATE")}
    filas = privilegios()
    malos = [(t, p, v) for t, p, v in filas
             if v != (p in ("SELECT", "INSERT") or (t, p) in esperado)]
    concedidos = sorted(f"{t}:{p}" for t, p, v in filas if v)
    RESULTADOS.append(("55 tras aq_otorgar_rls(): aquality_rls sin DELETE/TRUNCATE en las 7 tablas y sin UPDATE salvo "
                       "borradores_agente y ordenes", not malos, f"concedidos={concedidos}" if not malos else f"MAL {malos}"))

    # ── Resumen ──
    print("# Spike E5 — pruebas de borradores, registro normativo, órdenes y alertas")
    fallos = 0
    for n, ok, det in RESULTADOS:
        print(f"{'PASA' if ok else 'FALLA'} | {n} | {det}")
        fallos += 0 if ok else 1
    print(f"\nTotal: {len(RESULTADOS)} casos, {len(RESULTADOS) - fallos} pasan, {fallos} fallan")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
