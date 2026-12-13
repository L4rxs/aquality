"""Spike E0.8: contraseña de grafana_bi con parámetro, REFRESH CONCURRENTLY y lectura por grafana_bi."""
import os
from sqlalchemy import text
from api.core.conexion import crear_engine

url = os.environ["DATABASE_URL"]
eng = crear_engine(url)
CLAVE = "cambiar-en-instalacion"
VISTAS = ["mv_kpis_diarios_por_red", "mv_ianc_por_sector_diario", "mv_calidad_agua_resumen",
          "mv_alertas_por_tipo_semana", "mv_consumo_facturado_mensual", "mv_riesgo_tuberias"]
with eng.begin() as c:
    try:
        c.execute(text("ALTER ROLE grafana_bi WITH LOGIN PASSWORD :p"), {"p": CLAVE})
        print("ALTER ROLE ... PASSWORD :p con ClientCursor: aceptado")
    except Exception as e:
        print("ALTER ROLE ... PASSWORD :p falló:", type(e.orig).__name__, str(e.orig).splitlines()[0])
with eng.connect() as c:
    c = c.execution_options(isolation_level="AUTOCOMMIT")
    for v in VISTAS:
        c.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {v}"))
        n = c.execute(text(f"SELECT count(*) FROM {v}")).scalar()
        print(f"REFRESH CONCURRENTLY {v}: ok, {n} filas")
with eng.begin() as c:
    c.execute(text("SELECT set_config('role','aquality_rls',true), set_config('app.organizacion_id','1',true)"))
    try:
        c.execute(text("SELECT count(*) FROM mv_kpis_diarios_por_red"))
        print("aquality_rls lee las vistas BI: SÍ (no esperado)")
    except Exception as e:
        print("aquality_rls lee las vistas BI:", type(e.orig).__name__, str(e.orig).splitlines()[0])
bi = crear_engine(url.replace("aquality_app:cambiar-en-instalacion", f"grafana_bi:{CLAVE}"))
with bi.connect() as c:
    print("grafana_bi statement_timeout:", c.execute(text("SHOW statement_timeout")).scalar())
    for v in VISTAS:
        print(f"grafana_bi SELECT {v}:", c.execute(text(f"SELECT count(*) FROM {v}")).scalar())
    print("grafana_bi redes (id, codigo, nombre):", c.execute(text("SELECT count(*) FROM (SELECT id, codigo, nombre FROM redes WHERE activo) s")).scalar())
    for sql in ("SELECT * FROM redes", "SELECT count(*) FROM usuarios", "SELECT count(*) FROM bitacora_accesos", "SELECT pg_sleep(6)"):
        try:
            c.execute(text(sql)); print(f"grafana_bi '{sql}': permitido (no esperado)")
        except Exception as e:
            print(f"grafana_bi '{sql}':", type(e.orig).__name__, str(e.orig).splitlines()[0])
        c.rollback()
with eng.begin() as c:
    c.execute(text("ALTER ROLE grafana_bi WITH NOLOGIN PASSWORD NULL"))
