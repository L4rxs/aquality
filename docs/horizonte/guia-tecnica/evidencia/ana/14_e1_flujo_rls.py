"""Spike ANA/E1 (14): flujo de E1 sobre el esquema REAL (cadena Alembic 0001 → 0025 de E0 → 0026–0029 de E1).

Usa el código del repositorio sin modificarlo (api.core.database, api.core.rls,
api.services.telemetria_ia) en una copia de f9e802d. DATOS SINTÉTICOS DE PRUEBA:
dos organizaciones con una red cada una y 60 días de caudal horario inventado
(semilla fija) en telemetria_promedios.

Comprueba:
 1. telemetria_ia.series_horarias() dentro del contexto de la organización 1 no ve la red de la 2.
 2. Pronóstico por red (statsforecast) + métricas (utilsforecast) + escritura de
    pronostico_corridas y predicciones_demanda(corrida_id) con el rol aquality_rls.
 3. pronostico_corridas y balance_ipuf: INSERT sí, UPDATE/DELETE no (aq_permisos_rls),
    también después de volver a correr aq_otorgar_rls() (lo que hace el init en cada arranque).
 4. Insertar en la red de otra organización falla por la política.
 5. caudal_minimo_nocturno (ON CONFLICT DO UPDATE) y una alerta origen 'analitica'
    (organizacion_id la completa el disparador existente).
 6. El invariante de tests/test_f13_organizaciones.py (toda tabla con red_id tiene RLS y política).
 7. Borrar una red con el rol aquality_rls arrastra las filas E1 aunque el rol no tenga DELETE en ellas.
"""

import json
import sys
import time
from datetime import UTC, datetime, timedelta
from importlib.metadata import version

import numpy as np
import pandas as pd
from sqlalchemy import text

from api.core import rls
from api.core.database import sesion_de_sistema, sesion_de_tarea
from api.services import telemetria_ia

SEMILLA = 20261213
DIAS = 60


def sintetica(rng, base_ls, horas):
    idx = pd.date_range(end=datetime.now(UTC).replace(minute=0, second=0, microsecond=0), periods=horas, freq="h")
    h = idx.tz_convert("America/Bogota").hour.to_numpy()
    diaria = 0.35 * np.sin(2 * np.pi * (h - 6) / 24) + 0.15 * np.sin(4 * np.pi * (h - 6) / 24)
    semanal = np.where(idx.tz_convert("America/Bogota").dayofweek.to_numpy() >= 5, -0.08, 0.03)
    return idx, base_ls * (1 + diaria + semanal) * (1 + rng.normal(0, 0.04, len(idx)))


def preparar():
    rng = np.random.default_rng(SEMILLA)
    with sesion_de_sistema() as db:
        ids = {}
        for org, base in (("spk-org-a", 40.0), ("spk-org-b", 25.0)):
            o = db.execute(text("INSERT INTO organizaciones (codigo, nombre) VALUES (:c, :c) RETURNING id"), {"c": org}).scalar()
            r = db.execute(
                text("INSERT INTO redes (codigo, nombre, organizacion_id) VALUES (:c, :c, :o) RETURNING id"),
                {"c": f"red-{org}", "o": o},
            ).scalar()
            db.execute(text("INSERT INTO nodos (id, red_id, tipo) VALUES ('Q-ENTRADA', :r, 'junction')"), {"r": r})
            idx, val = sintetica(rng, base, DIAS * 24)
            db.execute(
                text("""INSERT INTO telemetria_promedios (red_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom, muestras)
                        VALUES (:r, 'Q-ENTRADA', :i, :f, 'caudal', :v, 12)"""),
                [{"r": r, "i": t.to_pydatetime(), "f": (t + pd.Timedelta(hours=1)).to_pydatetime(), "v": round(float(v), 4)}
                 for t, v in zip(idx, val, strict=True)],
            )
            ids[org] = (o, r)
    return ids


def pronosticar(db, red_id):
    from statsforecast import StatsForecast
    from statsforecast.models import MSTL, SeasonalNaive
    from utilsforecast import losses

    series = telemetria_ia.series_horarias(db, red_id, "caudal", 90)
    filas = [(f"{red_id}:{n}", ts, v) for n, pts in series.items() for ts, v in pts]
    df = pd.DataFrame(filas, columns=["unique_id", "ds", "y"])
    df["ds"] = pd.to_datetime(df["ds"], utc=True).dt.tz_localize(None)
    modelos = [SeasonalNaive(season_length=24, alias="SNaive24"), SeasonalNaive(season_length=168, alias="SNaive168"),
               MSTL(season_length=[24, 168], alias="MSTL")]
    sf = StatsForecast(models=modelos, freq="h", n_jobs=1)
    t = time.perf_counter()
    cv = sf.cross_validation(df=df, h=24, n_windows=7, step_size=24)
    seg_cv = time.perf_counter() - t
    met = {}
    for nombre, fn in (("mae", losses.mae), ("smape", losses.smape)):
        met[nombre] = fn(cv, models=["SNaive24", "SNaive168", "MSTL"]).drop(columns=["cutoff"], errors="ignore").groupby("unique_id").mean()
    fc = sf.forecast(df=df, h=24)
    return df, met, fc, seg_cv


def main():
    print("fecha:", datetime.now(UTC).strftime("%Y-%m-%d"))
    print("comando: PYTHONPATH=src python 14_e1_flujo_rls.py  (cwd = copia de f9e802d + migraciones 0021–0029)")
    print("python", sys.version.split()[0], "| statsforecast", version("statsforecast"), "| utilsforecast", version("utilsforecast"),
          "| SQLAlchemy", version("sqlalchemy"), "| psycopg", version("psycopg"))
    print("DATOS SINTÉTICOS DE PRUEBA (semilla", SEMILLA, ")")
    ids = preparar()
    (org_a, red_a), (org_b, red_b) = ids["spk-org-a"], ids["spk-org-b"]

    with rls.contexto(rls.de_organizacion(org_a)), sesion_de_tarea() as db:
        print("\n1) series_horarias en contexto org A: red A ->", len(telemetria_ia.series_horarias(db, red_a, "caudal", 90).get("Q-ENTRADA", [])),
              "horas; red B ->", telemetria_ia.series_horarias(db, red_b, "caudal", 90))
        df, met, fc, seg_cv = pronosticar(db, red_a)
        uid = f"{red_a}:Q-ENTRADA"
        mae = met["mae"].loc[uid]
        print(f"2) cross_validation (h=24, 7 ventanas): {seg_cv:.1f} s; MAE SNaive24 {mae['SNaive24']:.2f}, SNaive168 {mae['SNaive168']:.2f}, MSTL {mae['MSTL']:.2f} L/s (sintético)")
        supera = bool(mae["MSTL"] < mae["SNaive168"])
        corrida = db.execute(
            text("""INSERT INTO pronostico_corridas (red_id, serie_id, tipo_serie, modelo, modelo_base, horizonte_horas,
                        ventanas_validacion, metricas_modelo, metricas_base, supera_base, n_observaciones, datos_desde, datos_hasta, versiones)
                    VALUES (:r, :s, 'sensor_caudal', 'MSTL', 'SNaive168', 24, 7, CAST(:mm AS jsonb), CAST(:mb AS jsonb), :sup, :n, :d, :h, CAST(:v AS jsonb))
                    RETURNING id"""),
            {"r": red_a, "s": uid, "mm": json.dumps({"mae": float(mae["MSTL"]), "smape": float(met["smape"].loc[uid]["MSTL"])}),
             "mb": json.dumps({"mae": float(mae["SNaive168"]), "smape": float(met["smape"].loc[uid]["SNaive168"])}),
             "sup": supera, "n": len(df), "d": df["ds"].min().to_pydatetime().replace(tzinfo=UTC),
             "h": df["ds"].max().to_pydatetime().replace(tzinfo=UTC),
             "v": json.dumps({"statsforecast": version("statsforecast"), "utilsforecast": version("utilsforecast")})},
        ).scalar()
        db.execute(
            text("""INSERT INTO predicciones_demanda (nodo_id, "timestamp", demanda_predicha, horizonte_horas, modelo, red_id, corrida_id)
                    VALUES ('Q-ENTRADA', :t, :v, :hz, 'MSTL', :r, :c)"""),
            [{"t": row.ds.to_pydatetime().replace(tzinfo=UTC), "v": round(float(row.MSTL), 4), "hz": i + 1, "r": red_a, "c": corrida}
             for i, row in enumerate(fc.itertuples())],
        )
        print("   corrida", corrida, "supera_base =", supera, "| predicciones guardadas:",
              db.execute(text("SELECT count(*) FROM predicciones_demanda WHERE corrida_id = :c"), {"c": corrida}).scalar())
        db.execute(text("""INSERT INTO balance_ipuf (red_id, periodo_inicio, periodo_fin, volumen_entrada_m3, fuente_entrada,
                                volumen_facturado_m3, suscriptores_facturados, nota)
                           VALUES (:r, '2026-01-01', '2027-01-01', 1000000, 'macromedicion', 700000, 5000, 'Fórmula pendiente de cotejo')"""),
                   {"r": red_a})

    def intento(desc, sql, params):
        try:
            with rls.contexto(rls.de_organizacion(org_a)), sesion_de_tarea() as db:
                n = db.execute(text(sql), params).rowcount
            print(f"   {desc}: OK ({n} filas)")
        except Exception as exc:  # noqa: BLE001
            print(f"   {desc}: RECHAZADO -> {type(exc.__cause__ or exc).__name__}: {str(exc.__cause__ or exc).splitlines()[0]}")

    for ronda in ("antes", "después de volver a correr aq_otorgar_rls()"):
        if ronda.startswith("después"):
            with sesion_de_sistema() as db:
                db.execute(text("SELECT aq_otorgar_rls()"))
        print(f"\n3) permisos de aquality_rls ({ronda})")
        with sesion_de_sistema() as db:
            for t in ("pronostico_corridas", "balance_ipuf", "caudal_minimo_nocturno", "calibracion_grupos_rugosidad"):
                p = db.execute(text("""SELECT string_agg(privilege_type, ',' ORDER BY privilege_type) FROM information_schema.role_table_grants
                                       WHERE grantee = 'aquality_rls' AND table_name = :t"""), {"t": t}).scalar()
                print(f"   {t}: {p}")
        intento("UPDATE pronostico_corridas", "UPDATE pronostico_corridas SET supera_base = NOT supera_base", {})
        intento("DELETE balance_ipuf", "DELETE FROM balance_ipuf", {})

    print("\n4) aislamiento al escribir y leer")
    intento("INSERT balance_ipuf en la red de B desde A",
            """INSERT INTO balance_ipuf (red_id, periodo_inicio, periodo_fin, volumen_entrada_m3, fuente_entrada, volumen_facturado_m3,
               suscriptores_facturados) VALUES (:r, '2026-01-01', '2027-01-01', 1, 'macromedicion', 1, 1)""", {"r": red_b})
    intento("INSERT balance_ipuf con fuente 'simulacion'",
            """INSERT INTO balance_ipuf (red_id, periodo_inicio, periodo_fin, volumen_entrada_m3, fuente_entrada, volumen_facturado_m3,
               suscriptores_facturados) VALUES (:r, '2026-01-01', '2027-01-01', 1, 'simulacion', 1, 1)""", {"r": red_a})
    with rls.contexto(rls.de_organizacion(org_b)), sesion_de_tarea() as db:
        print("   org B ve corridas:", db.execute(text("SELECT count(*) FROM pronostico_corridas")).scalar(),
              "| balances:", db.execute(text("SELECT count(*) FROM balance_ipuf")).scalar())
    with rls.contexto(rls.CERRADO), sesion_de_tarea() as db:
        print("   contexto cerrado ve corridas:", db.execute(text("SELECT count(*) FROM pronostico_corridas")).scalar())

    print("\n5) caudal mínimo nocturno y alerta 'analitica'")
    with rls.contexto(rls.de_organizacion(org_a)), sesion_de_tarea() as db:
        serie = pd.Series({ts: v for ts, v in telemetria_ia.series_horarias(db, red_a, "caudal", 90)["Q-ENTRADA"]})
        local = serie.tz_convert("America/Bogota")
        noche = local[(local.index.hour >= 2) & (local.index.hour < 5)]
        g = noche.groupby(noche.index.date)
        filas = [{"r": red_a, "s": f"{red_a}:Q-ENTRADA", "n": d, "m": round(float(x.min()), 4), "h": x.idxmin().to_pydatetime(),
                  "c": int(x.size)} for d, x in g if x.size >= 2]
        sql = """INSERT INTO caudal_minimo_nocturno (red_id, serie_id, noche, mnf_ls, hora_minimo, horas_con_dato, ventana)
                 VALUES (:r, :s, :n, :m, :h, :c, '[02:00,05:00)')
                 ON CONFLICT (red_id, serie_id, noche) DO UPDATE SET mnf_ls = EXCLUDED.mnf_ls, hora_minimo = EXCLUDED.hora_minimo,
                     horas_con_dato = EXCLUDED.horas_con_dato, creado_en = now()"""
        db.execute(text(sql), filas)
        db.execute(text(sql), filas)  # recalcular: idempotente
        print("   noches guardadas (dos pasadas):", db.execute(text("SELECT count(*) FROM caudal_minimo_nocturno")).scalar())
        a = db.execute(text("""INSERT INTO alertas (red_id, nodo_id, tipo, severidad, descripcion, origen, detalle)
                               VALUES (:r, 'Q-ENTRADA', 'caudal_nocturno_alto', 'warning', 'CUSUM del MNF sobre h (prueba)', 'analitica',
                                       CAST(:d AS jsonb)) RETURNING organizacion_id"""),
                       {"r": red_a, "d": json.dumps({"metodo": "cusum_mnf", "k": 0.5, "h": 5, "reglas": ["CUSUM_K", "CUSUM_H"]})}).scalar()
        print("   alerta 'analitica' insertada; organizacion_id completado por el disparador =", a, "(org A =", org_a, ")")
    intento("alerta con tipo no permitido", "INSERT INTO alertas (red_id, tipo, severidad, origen) VALUES (:r, 'fuga_ia', 'info', 'analitica')",
            {"r": red_a})

    print("\n6) invariante de test_f13 (toda tabla con red_id u organizacion_id tiene RLS y política)")
    with sesion_de_sistema() as db:
        filas = db.execute(text("""
            SELECT c.relname, c.relrowsecurity, c.relispartition, (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) AS politicas
              FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
               AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND NOT a.attisdropped
                            AND a.attname IN ('red_id', 'organizacion_id', 'red_objetivo_id'))""")).all()
        print("   tablas revisadas:", len(filas), "| sin RLS:", [f.relname for f in filas if not f.relrowsecurity],
              "| sin política:", [f.relname for f in filas if not f.relispartition and f.politicas == 0])
        print("   reglas E1 en auditoria_reglas:", db.execute(text("""SELECT string_agg(codigo || '=' || coalesce(valor_min::text, '') || '/' ||
              coalesce(valor_max::text, ''), ', ' ORDER BY codigo) FROM auditoria_reglas WHERE nota LIKE 'E1%'""")).scalar())

    print("\n7) borrar la red A con el rol aquality_rls (cascada sobre tablas sin DELETE para el rol)")
    intento("DELETE FROM redes (red A)", "DELETE FROM redes WHERE id = :r", {"r": red_a})
    with sesion_de_sistema() as db:
        print("   filas E1 de la red A que quedan:", {t: db.execute(text(f"SELECT count(*) FROM {t} WHERE red_id = :r"), {"r": red_a}).scalar()
              for t in ("pronostico_corridas", "predicciones_demanda", "balance_ipuf", "caudal_minimo_nocturno")})


if __name__ == "__main__":
    main()
