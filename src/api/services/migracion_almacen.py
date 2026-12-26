# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Migración de los datos anteriores a F11 al repositorio de modelos y al almacén de objetos.

La corre el ``init`` en cada arranque (``scripts.inicializar_plataforma``); es
idempotente y sirve igual para una instalación nueva, para una de F27 con
datos y para un respaldo de F27 recién restaurado (sus volúmenes vuelven al
disco y aquí pasan al almacén):

1. Prepara el almacén (crea el bucket o contenedor con bloqueo de objetos).
2. Cada red sin versión adopta su ``red_activa.inp`` como primera versión,
   **con el mismo contenido y el mismo SHA-256** (`ModelStore.adoptar`). El
   archivo no se toca.
3. Sube cada archivo de los volúmenes anteriores (``epanet/auditoria``,
   ``reportes``, ``epanet/calibrados`` y ``epanet/modelos``) a la clave con su
   misma ruta relativa (``documentos.clave_de``), así las filas que guardan la
   ruta vieja (entre ellas las de documentos firmados, que la base no deja
   reescribir) se siguen leyendo y verificando con su SHA-256. Los PDF
   **firmados** (y los anulados, que fueron firmados) se suben con bloqueo de
   objeto: su inmutabilidad se mantiene también en el almacenamiento.

F27b: el paso 3 lee todos los archivos y los compara con el almacén, lo que en
una instalación con años de reportes alarga cada arranque. Al terminar se deja
en el almacén una marca (``CLAVE_MARCA``) con la huella del listado de los
volúmenes (ruta, tamaño y fecha de cada archivo, sin leerlos) y de las claves
firmadas. Si en el arranque siguiente la huella es la misma, no hay nada nuevo
que subir y el paso se omite. Un respaldo restaurado, un archivo nuevo o un
almacén vacío cambian la huella (o borran la marca) y el paso vuelve a correr.
``INIT_FORZAR_MIGRACION=1`` lo fuerza.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from typing import Any

from sqlalchemy import Engine, text

from api.services import documentos
from api.services.almacen import ObjetoInmutable, almacen

logger = logging.getLogger(__name__)


def claves_firmadas(conn: Any) -> set[str]:
    """Claves de los PDF firmados o anulados (documentos que fueron firmados)."""
    filas = conn.execute(
        text("""
        SELECT signed_pdf_path AS pdf_firmado_ruta FROM signed_documents
         WHERE status IN ('firmado', 'anulado') AND signed_pdf_path IS NOT NULL
    """)
    ).scalars()
    return {c for c in (documentos.clave_de(r) for r in filas) if c}


def adoptar_modelos(engine: Engine) -> list[str]:
    """Cada red sin versión adopta su ``red_activa.inp`` (una transacción por red)."""
    from api.services.modelos import ModelStore

    with engine.connect() as conn:
        redes = [r[0] for r in conn.execute(text("SELECT code AS codigo FROM networks WHERE model_version_id IS NULL"))]
    adoptadas = []
    for codigo in redes:
        with engine.begin() as conn:
            version = ModelStore(conn).adoptar(codigo)
        if version is not None:
            adoptadas.append(codigo)
            logger.info("Red %s: modelo adoptado como versión %s (%s…)", codigo, version.numero, version.sha256[:12])
    return adoptadas


CLAVE_MARCA = "sistema/migracion-volumenes.json"


def huella_volumenes(engine: Engine) -> str:
    """Huella del listado de los volúmenes y de las claves firmadas (sin leer los archivos)."""
    with engine.connect() as conn:
        firmadas = sorted(claves_firmadas(conn))
    h = hashlib.sha256()
    for prefijo in documentos.prefijos_volumen():
        raiz = next((r for r in documentos.raices_volumen(prefijo) if r.is_dir()), None)
        if raiz is None:
            continue
        for ruta in sorted(p for p in raiz.rglob("*") if p.is_file()):
            relativa = ruta.relative_to(raiz)
            if any(parte.startswith(".") for parte in relativa.parts):
                continue
            st = ruta.stat()
            h.update(f"{prefijo}/{relativa.as_posix()}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    h.update(b"firmadas\n")
    for clave in firmadas:
        h.update(f"{clave}\n".encode())
    return h.hexdigest()


def _marca_vigente(a: Any, huella: str) -> bool:
    if os.getenv("INIT_FORZAR_MIGRACION") == "1" or not a.existe(CLAVE_MARCA):
        return False
    try:
        return bool(json.loads(a.leer(CLAVE_MARCA)).get("huella") == huella)
    except ValueError, AttributeError:
        return False


def subir_volumenes(engine: Engine) -> dict[str, int]:
    """Sube los archivos de los volúmenes anteriores a F11 (los firmados, inmutables)."""
    a = almacen()
    with engine.connect() as conn:
        firmadas = claves_firmadas(conn)
    conteo = {"subidos": 0, "ya_estaban": 0, "bloqueados": 0, "conflictos": 0}
    for prefijo in documentos.prefijos_volumen():
        raiz = next((r for r in documentos.raices_volumen(prefijo) if r.is_dir()), None)
        if raiz is None:
            continue
        for ruta in sorted(p for p in raiz.rglob("*") if p.is_file()):
            if any(parte.startswith(".") for parte in ruta.relative_to(raiz).parts):
                continue
            clave = f"{prefijo}/{ruta.relative_to(raiz).as_posix()}"
            inmutable = clave in firmadas
            datos = ruta.read_bytes()
            existia = a.existe(clave)
            try:
                if existia and a.leer(clave) == datos and (not inmutable or a.es_inmutable(clave)):
                    conteo["ya_estaban"] += 1
                    continue
                a.guardar(clave, datos, inmutable=inmutable)
            except ObjetoInmutable:
                # Ya hay un objeto bloqueado distinto con esa clave: no se toca y se avisa
                logger.error("Migración: %s ya existe bloqueado con otro contenido; se conserva", clave)
                conteo["conflictos"] += 1
                continue
            conteo["subidos" if not existia else "ya_estaban"] += 1
            conteo["bloqueados"] += int(inmutable)
    # Firmados que ya estaban en el almacén sin bloqueo (p. ej. subidos con el bloqueo desactivado)
    for clave in sorted(firmadas):
        if a.existe(clave) and not a.es_inmutable(clave):
            a.guardar(clave, a.leer(clave), inmutable=True)
            conteo["bloqueados"] += 1
    return conteo


def migrar(engine: Engine) -> dict[str, Any]:
    """Prepara el almacén, adopta los modelos y sube los volúmenes. Idempotente."""
    a = almacen()
    a.preparar()
    adoptadas = adoptar_modelos(engine)
    huella = huella_volumenes(engine)
    if _marca_vigente(a, huella):
        archivos: dict[str, Any] = {"omitido": "sin cambios en los volúmenes desde el arranque anterior"}
    else:
        archivos = subir_volumenes(engine)
        a.guardar(
            CLAVE_MARCA,
            json.dumps({"huella": huella, "archivos": archivos}).encode(),
            tipo_contenido="application/json",
        )
    resultado = {"almacen": a.descripcion(), "modelos_adoptados": adoptadas, "archivos": archivos}
    logger.info(
        "Almacén %s: %d modelos adoptados; archivos %s",
        a.descripcion(),
        len(adoptadas),
        archivos,
    )
    return resultado
