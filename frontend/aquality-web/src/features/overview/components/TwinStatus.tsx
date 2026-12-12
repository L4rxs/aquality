// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import Link from "next/link";
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import { DEMO_MODE } from "@/lib/demo";
import { useUIStore } from "@/store/uiStore";
import { fmtDateTime, fmtInt, fmtNum, timeAgo } from "@/lib/format";

type RowProps = {
  ok: boolean;
  title: string;
  detail: string;
  /** Severidad cuando la fila no está bien. */
  severity?: "warning" | "alarm";
};

// Fila de comprobación: lo que está bien va en gris; solo lo anormal toma color.
function CheckRow({ ok, title, detail, severity = "warning" }: RowProps) {
  const tone = ok ? "" : severity === "alarm" ? "text-status-alarm" : "text-status-warning";
  return (
    <>
      <span className={ok ? "text-fg-muted" : tone} aria-hidden>
        {ok ? "✓" : severity === "alarm" ? "■" : "▲"}
      </span>
      <div>
        <div className={`font-semibold ${tone}`}>{title}</div>
        <div className="metric-value text-sm text-fg-muted">{detail}</div>
      </div>
    </>
  );
}

/** Estado del modelo, del pronóstico, del detector de anomalías y de la telemetría. */
export function TwinStatus({ data }: { data: OverviewData }) {
  const isBackendConnected = useUIStore((s) => s.isBackendConnected);
  const m = data.modelo_epanet;
  const ia = data.ia;
  const hayModelo = m.nodos > 0;
  const sinTelemetria = ia.deteccion_disponible === false || ia.stumpy_anomalias_7d == null;
  // F24c (D-M2-11): puede haber lecturas sin horas suficientes para la detección, y pueden ser de prueba
  const sensores = ia.telemetria_sensores ?? 0;
  const origenLecturas = ia.telemetria_solo_prueba ? " (solo datos de prueba)" : ia.telemetria_con_prueba ? " (incluye datos de prueba)" : "";
  const faltanHoras =
    sensores > 0 && ia.horas_requeridas_deteccion != null
      ? `${fmtInt(sensores)} ${sensores === 1 ? "sensor" : "sensores"} con lecturas${origenLecturas}, pero la detección necesita ${fmtInt(ia.horas_requeridas_deteccion)} h de presión en 7 días (hay ${fmtInt(ia.horas_presion ?? 0)} h)`
      : null;

  return (
    <section aria-label="Estado del gemelo" className="rounded-lg bg-surface-card px-4 py-3">
      <h2 className="mb-1.5 text-lg font-bold">Estado del gemelo</h2>
      <div className="grid grid-cols-[24px_minmax(0,1fr)] gap-x-2.5 gap-y-3 pt-1.5">
        <CheckRow
          ok={hayModelo && m.calibrado}
          title={!hayModelo ? "Sin modelo cargado" : m.calibrado ? "Modelo calibrado" : "Modelo sin calibración aprobada"}
          detail={
            hayModelo
              ? `${m.version} · ${fmtInt(m.nodos)} nodos · ${fmtInt(m.tuberias)} tuberías`
              : "Carga un archivo .inp desde Añadir red hidráulica"
          }
        />
        <CheckRow
          ok={!!m.ultima_carga_inp}
          title={m.ultima_carga_inp ? "Modelo cargado" : "Sin fecha de carga"}
          detail={m.ultima_carga_inp ? `Última carga: ${fmtDateTime(m.ultima_carga_inp)}` : "No hay registro de la última carga"}
        />
        <CheckRow
          ok={!ia.ia_sin_datos && !!ia.ultima_prediccion}
          title={ia.ia_sin_datos || !ia.ultima_prediccion ? "Sin pronóstico vigente" : "Pronóstico vigente"}
          detail={
            ia.ia_sin_datos || !ia.ultima_prediccion
              ? "Lanza una predicción desde Pronóstico"
              : `${ia.nhits_version ?? "N-HiTS"} · actualizado ${timeAgo(ia.ultima_prediccion)} · error ${ia.nhits_mape_7d == null ? "sin datos" : `${fmtNum(ia.nhits_mape_7d)} %`}`
          }
        />
        {ia.deteccion_disponible === false || ia.stumpy_anomalias_7d == null || ia.stumpy_breakdown == null ? (
          // F5: sin telemetría real no hay detección; no se muestra "sin anomalías"
          <>
            <span className="text-fg-muted" aria-hidden>—</span>
            <div>
              <div className="font-semibold">{sensores > 0 ? "Detección sin datos suficientes" : "Sin datos de sensores"}</div>
              <div className="metric-value text-sm text-fg-muted">
                {faltanHoras ?? ia.mensaje_sin_sensores ?? "Sin datos de sensores: la detección requiere telemetría real"}
              </div>
            </div>
          </>
        ) : (
          <CheckRow
            ok={ia.stumpy_anomalias_7d === 0}
            severity={ia.stumpy_breakdown.critical > 0 ? "alarm" : "warning"}
            title={
              ia.stumpy_anomalias_7d === 0
                ? "Sin anomalías en 7 días"
                : `${ia.stumpy_anomalias_7d} anomalías en 7 días`
            }
            detail={`STUMPY sobre telemetría · ${ia.stumpy_breakdown.critical} críticas · ${ia.stumpy_breakdown.warning} medias · ${ia.stumpy_breakdown.info} leves`}
          />
        )}
        {/* F27b: la conexión con el servidor no es telemetría; sin sensores, se dice */}
        {isBackendConnected && !DEMO_MODE && sinTelemetria ? (
          <>
            <span className="text-fg-muted" aria-hidden>—</span>
            <div>
              <div className="font-semibold">
                {sensores > 0 ? `Servidor en línea · telemetría${origenLecturas}` : "Servidor en línea · sin telemetría"}
              </div>
              <div className="metric-value text-sm text-fg-muted" data-testid="estado-telemetria">
                {sensores > 0
                  ? `${fmtInt(sensores)} ${sensores === 1 ? "sensor" : "sensores"} con lecturas en 7 días${ia.telemetria_solo_prueba ? "; son datos de prueba sembrados, no de la red" : ""}`
                  : "No llegan datos de sensores de esta red"}
              </div>
            </div>
          </>
        ) : (
          <CheckRow
            ok={isBackendConnected}
            severity="alarm"
            title={isBackendConnected ? "Telemetría en línea" : "Sin conexión con el servidor"}
            detail={DEMO_MODE ? "Datos simulados (modo demo)" : isBackendConnected ? "Recibiendo datos de sensores" : "Se muestran los últimos datos recibidos"}
          />
        )}
      </div>
    </section>
  );
}

const ACCIONES = [
  { href: "/escenarios", label: "Simular un escenario" },
  { href: "/watermain", label: "Analizar un cierre" },
  { href: "/telecontrol", label: "Maniobra de válvulas" },
  { href: "/reportes", label: "Reporte SSPD" },
];

/** Accesos directos a las tareas del turno. */
export function ShiftActions() {
  return (
    <nav aria-label="Acciones de turno" className="flex flex-1 flex-col gap-2.5 rounded-lg bg-surface-card px-4 pt-3 pb-4">
      <h2 className="mb-0.5 text-lg font-bold">Acciones de turno</h2>
      <Link
        href="/mapa"
        className="flex h-[52px] items-center justify-between rounded-md bg-fg px-4 text-base font-bold text-surface-base transition-colors hover:bg-fg/90"
      >
        Abrir el mapa
        <span aria-hidden>→</span>
      </Link>
      {ACCIONES.map((a) => (
        <Link
          key={a.href}
          href={a.href}
          className="flex h-12 items-center justify-between rounded-md border border-line-strong px-4 font-semibold text-fg transition-colors hover:border-fg-subtle"
        >
          {a.label}
          <span aria-hidden>→</span>
        </Link>
      ))}
    </nav>
  );
}
