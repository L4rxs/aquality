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
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import Engine, text

from api.services import documentos
from api.services.almacen import ObjetoInmutable, almacen

logger = logging.getLogger(__name__)


def claves_firmadas(conn: Any) -> set[str]:
    """Claves de los PDF firmados o anulados (documentos que fueron firmados)."""
    filas = conn.execute(
        text("""
        SELECT pdf_firmado_ruta FROM documentos_firmados
         WHERE estado IN ('firmado', 'anulado') AND pdf_firmado_ruta IS NOT NULL
    """)
    ).scalars()
    return {c for c in (documentos.clave_de(r) for r in filas) if c}


def adoptar_modelos(engine: Engine) -> list[str]:
    """Cada red sin versión adopta su ``red_activa.inp`` (una transacción por red)."""
    from api.services.modelos import ModelStore

    with engine.connect() as conn:
        redes = [r[0] for r in conn.execute(text("SELECT codigo FROM municipios WHERE modelo_version_id IS NULL"))]
    adoptadas = []
    for codigo in redes:
        with engine.begin() as conn:
            version = ModelStore(conn).adoptar(codigo)
        if version is not None:
            adoptadas.append(codigo)
            logger.info("Red %s: modelo adoptado como versión %s (%s…)", codigo, version.numero, version.sha256[:12])
    return adoptadas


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
    archivos = subir_volumenes(engine)
    resultado = {"almacen": a.descripcion(), "modelos_adoptados": adoptadas, "archivos": archivos}
    logger.info(
        "Almacén %s: %d modelos adoptados; archivos %s",
        a.descripcion(),
        len(adoptadas),
        archivos,
    )
    return resultado
