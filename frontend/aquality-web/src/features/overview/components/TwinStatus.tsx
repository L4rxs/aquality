// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import Link from "next/link";
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import { DEMO_MODE } from "@/lib/demo";
import { useUIStore } from "@/store/uiStore";
import { fmtDateTime, fmtInt, fmtNum, timeAgo } from "@/lib/format";
import { forecastModelName } from "@/lib/forecastModels";

type RowProps = {
  ok: boolean;
  title: string;
  detail: string;
  /** Severity when the row is not right. */
  severity?: "warning" | "alarm";
};

// Check row: what is right goes in grey; only the abnormal takes colour.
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

/** Status of the model, the forecast, the anomaly detector and the telemetry. */
export function TwinStatus({ data }: { data: OverviewData }) {
  const isBackendConnected = useUIStore((s) => s.isBackendConnected);
  const m = data.epanet_model;
  const ai = data.ai;
  const hasModel = m.nodes > 0;
  const noTelemetry = ai.detection_available === false || ai.stumpy_anomalies_7d == null;
  // F24c (D-M2-11): there may be readings without enough hours for the detection, and they may be
  // test ones
  const sensors = ai.telemetry_sensors ?? 0;
  const readingsOrigin = ai.telemetry_only_test ? " (solo datos de prueba)" : ai.telemetry_with_test ? " (incluye datos de prueba)" : "";
  const missingHours =
    sensors > 0 && ai.detection_required_hours != null
      ? `${fmtInt(sensors)} ${sensors === 1 ? "sensor" : "sensores"} con lecturas${readingsOrigin}, pero la detección necesita ${fmtInt(ai.detection_required_hours)} h de presión en 7 días (hay ${fmtInt(ai.pressure_hours)} h)`
      : null;

  return (
    <section aria-label="Estado del gemelo" className="rounded-lg bg-surface-card px-4 py-3">
      <h2 className="mb-1.5 text-lg font-bold">Estado del gemelo</h2>
      <div className="grid grid-cols-[24px_minmax(0,1fr)] gap-x-2.5 gap-y-3 pt-1.5">
        <CheckRow
          ok={hasModel && m.is_calibrated}
          title={!hasModel ? "Sin modelo cargado" : m.is_calibrated ? "Modelo calibrado" : "Modelo sin calibración aprobada"}
          detail={
            hasModel
              ? `${m.version} · ${fmtInt(m.nodes)} nodos · ${fmtInt(m.pipes)} tuberías`
              : "Carga un archivo .inp desde Añadir red hidráulica"
          }
        />
        <CheckRow
          ok={!!m.last_inp_load}
          title={m.last_inp_load ? "Modelo cargado" : "Sin fecha de carga"}
          detail={m.last_inp_load ? `Última carga: ${fmtDateTime(m.last_inp_load)}` : "No hay registro de la última carga"}
        />
        <CheckRow
          ok={!ai.ai_without_data && !!ai.last_forecast}
          title={ai.ai_without_data || !ai.last_forecast ? "Sin pronóstico vigente" : "Pronóstico vigente"}
          detail={
            ai.ai_without_data || !ai.last_forecast
              ? "Requiere 28 días seguidos de caudal medido"
              : `${ai.forecast_model ? forecastModelName(ai.forecast_model) : "Varios modelos"} · actualizado ${timeAgo(ai.last_forecast)} · error ${ai.forecast_error_pct == null ? "sin datos" : `${fmtNum(ai.forecast_error_pct)} %`}`
          }
        />
        {ai.detection_available === false || ai.stumpy_anomalies_7d == null || ai.stumpy_breakdown == null ? (
          // F5: without real telemetry there is no detection; "sin anomalías" is not shown
          <>
            <span className="text-fg-muted" aria-hidden>—</span>
            <div>
              <div className="font-semibold">{sensors > 0 ? "Detección sin datos suficientes" : "Sin datos de sensores"}</div>
              <div className="metric-value text-sm text-fg-muted">
                {missingHours ?? ai.no_sensors_message ?? "Sin datos de sensores: la detección requiere telemetría real"}
              </div>
            </div>
          </>
        ) : (
          <CheckRow
            ok={ai.stumpy_anomalies_7d === 0}
            severity={ai.stumpy_breakdown.critical > 0 ? "alarm" : "warning"}
            title={
              ai.stumpy_anomalies_7d === 0
                ? "Sin anomalías en 7 días"
                : `${ai.stumpy_anomalies_7d} anomalías en 7 días`
            }
            detail={`STUMPY sobre telemetría · ${ai.stumpy_breakdown.critical} críticas · ${ai.stumpy_breakdown.warning} medias · ${ai.stumpy_breakdown.info} leves`}
          />
        )}
        {/* F27b: the connection to the server is not telemetry; without sensors, it says so */}
        {isBackendConnected && !DEMO_MODE && noTelemetry ? (
          <>
            <span className="text-fg-muted" aria-hidden>—</span>
            <div>
              <div className="font-semibold">
                {sensors > 0 ? `Servidor en línea · telemetría${readingsOrigin}` : "Servidor en línea · sin telemetría"}
              </div>
              <div className="metric-value text-sm text-fg-muted" data-testid="estado-telemetria">
                {sensors > 0
                  ? `${fmtInt(sensors)} ${sensors === 1 ? "sensor" : "sensores"} con lecturas en 7 días${ai.telemetry_only_test ? "; son datos de prueba sembrados, no de la red" : ""}`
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

const ACTIONS = [
  { href: "/scenarios", label: "Simular un escenario" },
  { href: "/watermain", label: "Analizar un cierre" },
  { href: "/remote-control", label: "Maniobra de válvulas" },
  { href: "/reports", label: "Reporte SSPD" },
];

/** Shortcuts to the tasks of the shift. */
export function ShiftActions() {
  return (
    <nav aria-label="Acciones de turno" className="flex flex-1 flex-col gap-2.5 rounded-lg bg-surface-card px-4 pt-3 pb-4">
      <h2 className="mb-0.5 text-lg font-bold">Acciones de turno</h2>
      <Link
        href="/map"
        className="flex h-[52px] items-center justify-between rounded-md bg-fg px-4 text-base font-bold text-surface-base transition-colors hover:bg-fg/90"
      >
        Abrir el mapa
        <span aria-hidden>→</span>
      </Link>
      {ACTIONS.map((a) => (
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
