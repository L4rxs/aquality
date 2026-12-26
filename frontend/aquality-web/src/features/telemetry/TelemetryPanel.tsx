// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React, { useMemo } from "react";
import ModulePanel, { ModulePanelMessage, ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import HydraulicIcon from "@/components/map/HydraulicIcon";
import Series from "@/components/charts/Series";
import { useTelemetry, type Sensor } from "@/hooks/useTelemetry";
import { useNetworks } from "@/hooks/useNetworks";
import { describeApiError } from "@/lib/api/errors";
import { fmtHour, fmtNum, timeAgo } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

// Reading order: first what has to be attended to.
const PRIORITY: Record<Sensor["status"], number> = { bajo: 0, alto: 1, sin_conexion: 2, normal: 3 };

const DECIMALS: Record<Sensor["type"], number> = { presion: 1, caudal: 1, cloro: 2 };

/** Text, shape and colour of the status. Normal carries neither colour nor mark. */
function visualStatus(s: Sensor): { text: string; marker: string; class: string } {
  if (s.status === "bajo") return { text: "bajo la banda", marker: "■", class: "text-status-alarm" };
  if (s.status === "alto") return { text: "sobre la banda", marker: "▲", class: "text-status-warning" };
  if (s.status === "sin_conexion") return { text: "sin conexión", marker: "—", class: "text-fg-muted" };
  return { text: "normal", marker: "", class: "text-fg-muted" };
}

function trendText(s: Sensor): string {
  const t = s.hourly_trend;
  if (t == null) return "Sin tendencia (pocas lecturas)";
  const threshold = s.type === "cloro" ? 0.01 : 0.1;
  if (Math.abs(t) < threshold) return "Estable";
  return `${t > 0 ? "Sube" : "Baja"} ${fmtNum(Math.abs(t), DECIMALS[s.type])} ${s.unit}/h`;
}

function bandText(s: Sensor): string {
  const { min, max } = s.band;
  if (min == null && max == null) return "sin banda normal";
  if (min != null && max != null) return `banda ${fmtNum(min)}–${fmtNum(max)} ${s.unit}`;
  return min != null ? `normal desde ${fmtNum(min)} ${s.unit}` : `normal hasta ${fmtNum(max as number)} ${s.unit}`;
}

function SensorCard({ sensor, hours, onGo }: { sensor: Sensor; hours: string[]; onGo?: () => void }) {
  const e = visualStatus(sensor);
  const value = sensor.value == null ? "—" : fmtNum(sensor.value, DECIMALS[sensor.type]);
  const outside = sensor.status === "bajo" || sensor.status === "alto";
  return (
    <article
      aria-label={`${sensor.name} en ${sensor.node_id}: ${value} ${sensor.unit}, ${e.text}`}
      className="tarjeta-interactiva flex flex-col gap-2 rounded-lg bg-surface-base px-3.5 pt-3 pb-2.5"
    >
      <header className="flex flex-col gap-0.5">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-2 text-[13px] text-fg-muted">
            <HydraulicIcon name={sensor.type === "caudal" ? "medidor" : "sensor"} size={18} className="shrink-0" />
            {sensor.name}
          </span>
          {sensor.status !== "normal" && (
            <span className={`shrink-0 text-[13px] font-bold ${e.class}`}>
              <span aria-hidden>{e.marker} </span>
              {e.text}
            </span>
          )}
        </div>
        <div className="truncate font-mono text-[13px] text-fg" title={sensor.node_id}>
          {sensor.node_id}
        </div>
      </header>

      <div className="flex items-baseline justify-between gap-2">
        <span className="whitespace-nowrap">
          <span className={`metric-value text-[26px] font-bold ${outside ? e.class : "text-fg"}`}>{value}</span>
          <span className="ml-1 text-fg-muted">{sensor.unit}</span>
        </span>
        <span className="whitespace-nowrap text-right text-[13px] text-fg-muted">{trendText(sensor)}</span>
      </div>

      <Series
        values={sensor.series}
        band={sensor.band}
        height={46}
        tag={`${sensor.name} de ${sensor.node_id}, últimas 24 horas: mínimo ${
          sensor.minimum_24h == null ? "sin dato" : fmtNum(sensor.minimum_24h, DECIMALS[sensor.type])
        }, máximo ${sensor.maximum_24h == null ? "sin dato" : fmtNum(sensor.maximum_24h, DECIMALS[sensor.type])} ${sensor.unit}`}
      />
      <div className="flex justify-between text-[12px] text-fg-subtle" aria-hidden data-variable-visual>
        <span>{hours[0] ? fmtHour(hours[0]) : ""}</span>
        <span>{hours.length ? fmtHour(hours[hours.length - 1]) : ""}</span>
      </div>

      <footer className="flex items-center justify-between gap-2 border-t border-line pt-1.5 text-[13px] text-fg-muted">
        <span className="min-w-0">
          <span className="block" data-variable-visual>{timeAgo(sensor.last_reading)}</span>
          <span className="block truncate">{bandText(sensor)}</span>
        </span>
        {onGo && (
          <button
            type="button"
            onClick={onGo}
            className="pulsable h-11 shrink-0 whitespace-nowrap rounded-md px-2 font-semibold text-fg hover:bg-surface-base"
          >
            Ir al sensor
          </button>
        )}
      </footer>
    </article>
  );
}

/**
 * Telemetry (F24b): one card per sensor with its value, a 24 h mini chart over the normal band,
 * trend and status. Real measurements only: without sensors, the module says so and draws no
 * series.
 */
export default function TelemetryPanel() {
  const activeNetworkId = useActiveNetworkId();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const { data: networks } = useNetworks();
  const networkName = networks?.find((r) => r.id === activeNetworkId)?.name ?? "";
  const { data, isLoading, error } = useTelemetry(activeNetworkId);

  const sorted = useMemo(
    () =>
      [...(data?.sensors ?? [])].sort(
        (a, b) => PRIORITY[a.status] - PRIORITY[b.status] || a.node_id.localeCompare(b.node_id)
      ),
    [data]
  );

  if (isLoading) return <ModulePanelSkeleton width={760} />;
  if (error || !data) {
    return (
      <ModulePanelMessage
        width={760}
        title="No se pudo cargar la telemetría"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }

  const outside = sorted.filter((s) => s.status === "bajo" || s.status === "alto").length;
  const noConnection = sorted.filter((s) => s.status === "sin_conexion").length;

  return (
    <ModulePanel title={`Telemetría · ${networkName}`} width={760}>
      {data.no_data ? (
        <div className="flex max-w-[62ch] flex-col gap-2 py-2">
          <h3 className="flex items-center gap-2 text-lg font-bold">
            <HydraulicIcon name="sensor" size={22} className="text-fg-muted" />
            Sin datos de sensores
          </h3>
          <p className="text-fg-muted">
            Esta red no tiene lecturas de telemetría en las últimas 24 horas, así que no hay tarjetas que mostrar. El
            módulo nunca dibuja series simuladas como si fueran mediciones.
          </p>
          <p className="text-fg-muted">
            Las lecturas llegan por el conector SCADA o por la ingesta HTTP (<span className="font-mono">POST /api/v1/telemetry/ingesta</span>).
            Mientras tanto, la presión y la demanda de la última simulación están en el centro de operaciones, rotuladas
            como simulación.
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-fg-muted" aria-live="polite">
            {sorted.length} {sorted.length === 1 ? "sensor" : "sensores"} · últimas 24 horas
            {outside > 0 && (
              <span className="font-bold text-status-alarm">
                {" "}
                · <span aria-hidden>■ </span>
                {outside} fuera de banda
              </span>
            )}
            {noConnection > 0 && <span> · {noConnection} sin conexión</span>}
          </p>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(230px,1fr))] gap-3">
            {sorted.map((s) => (
              <SensorCard
                key={`${s.node_id}-${s.type}`}
                sensor={s}
                hours={data.hours}
                onGo={s.lon != null && s.lat != null ? () => setMapFocusTarget({ center: [s.lon as number, s.lat as number], zoom: 17 }) : undefined}
              />
            ))}
          </div>
        </div>
      )}
    </ModulePanel>
  );
}
