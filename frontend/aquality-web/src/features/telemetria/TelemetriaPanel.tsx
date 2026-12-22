// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React, { useMemo } from "react";
import ModulePanel, { ModulePanelMessage, ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import IconoHidraulico from "@/components/mapa/IconoHidraulico";
import Serie from "@/components/graficas/Serie";
import { useTelemetria, type Sensor } from "@/hooks/useTelemetria";
import { useRedes } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
import { fmtHour, fmtNum, timeAgo } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

// Orden de lectura: primero lo que hay que atender.
const PRIORIDAD: Record<Sensor["estado"], number> = { bajo: 0, alto: 1, sin_conexion: 2, normal: 3 };

const DECIMALES: Record<Sensor["tipo"], number> = { presion: 1, caudal: 1, cloro: 2 };

/** Texto, forma y color del estado. Lo normal no lleva color ni marca. */
function estadoVisual(s: Sensor): { texto: string; marca: string; clase: string } {
  if (s.estado === "bajo") return { texto: "bajo la banda", marca: "■", clase: "text-status-alarm" };
  if (s.estado === "alto") return { texto: "sobre la banda", marca: "▲", clase: "text-status-warning" };
  if (s.estado === "sin_conexion") return { texto: "sin conexión", marca: "—", clase: "text-fg-muted" };
  return { texto: "normal", marca: "", clase: "text-fg-muted" };
}

function textoTendencia(s: Sensor): string {
  const t = s.tendencia_por_hora;
  if (t == null) return "Sin tendencia (pocas lecturas)";
  const umbral = s.tipo === "cloro" ? 0.01 : 0.1;
  if (Math.abs(t) < umbral) return "Estable";
  return `${t > 0 ? "Sube" : "Baja"} ${fmtNum(Math.abs(t), DECIMALES[s.tipo])} ${s.unidad}/h`;
}

function textoBanda(s: Sensor): string {
  const { min, max } = s.banda;
  if (min == null && max == null) return "sin banda normal";
  if (min != null && max != null) return `banda ${fmtNum(min)}–${fmtNum(max)} ${s.unidad}`;
  return min != null ? `normal desde ${fmtNum(min)} ${s.unidad}` : `normal hasta ${fmtNum(max as number)} ${s.unidad}`;
}

function TarjetaSensor({ sensor, horas, onIr }: { sensor: Sensor; horas: string[]; onIr?: () => void }) {
  const e = estadoVisual(sensor);
  const valor = sensor.valor == null ? "—" : fmtNum(sensor.valor, DECIMALES[sensor.tipo]);
  const fuera = sensor.estado === "bajo" || sensor.estado === "alto";
  return (
    <article
      aria-label={`${sensor.nombre} en ${sensor.nodo_id}: ${valor} ${sensor.unidad}, ${e.texto}`}
      className="tarjeta-interactiva flex flex-col gap-2 rounded-lg bg-surface-base px-3.5 pt-3 pb-2.5"
    >
      <header className="flex flex-col gap-0.5">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-2 text-[13px] text-fg-muted">
            <IconoHidraulico nombre={sensor.tipo === "caudal" ? "medidor" : "sensor"} size={18} className="shrink-0" />
            {sensor.nombre}
          </span>
          {sensor.estado !== "normal" && (
            <span className={`shrink-0 text-[13px] font-bold ${e.clase}`}>
              <span aria-hidden>{e.marca} </span>
              {e.texto}
            </span>
          )}
        </div>
        <div className="truncate font-mono text-[13px] text-fg" title={sensor.nodo_id}>
          {sensor.nodo_id}
        </div>
      </header>

      <div className="flex items-baseline justify-between gap-2">
        <span className="whitespace-nowrap">
          <span className={`metric-value text-[26px] font-bold ${fuera ? e.clase : "text-fg"}`}>{valor}</span>
          <span className="ml-1 text-fg-muted">{sensor.unidad}</span>
        </span>
        <span className="whitespace-nowrap text-right text-[13px] text-fg-muted">{textoTendencia(sensor)}</span>
      </div>

      <Serie
        valores={sensor.serie}
        banda={sensor.banda}
        alto={46}
        etiqueta={`${sensor.nombre} de ${sensor.nodo_id}, últimas 24 horas: mínimo ${
          sensor.minimo_24h == null ? "sin dato" : fmtNum(sensor.minimo_24h, DECIMALES[sensor.tipo])
        }, máximo ${sensor.maximo_24h == null ? "sin dato" : fmtNum(sensor.maximo_24h, DECIMALES[sensor.tipo])} ${sensor.unidad}`}
      />
      <div className="flex justify-between text-[12px] text-fg-subtle" aria-hidden data-variable-visual>
        <span>{horas[0] ? fmtHour(horas[0]) : ""}</span>
        <span>{horas.length ? fmtHour(horas[horas.length - 1]) : ""}</span>
      </div>

      <footer className="flex items-center justify-between gap-2 border-t border-line pt-1.5 text-[13px] text-fg-muted">
        <span className="min-w-0">
          <span className="block" data-variable-visual>{timeAgo(sensor.ultima_lectura)}</span>
          <span className="block truncate">{textoBanda(sensor)}</span>
        </span>
        {onIr && (
          <button
            type="button"
            onClick={onIr}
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
 * Telemetría (F24b): una tarjeta por sensor con su valor, minigráfico de 24 h
 * sobre la banda normal, tendencia y estado. Solo mediciones reales: sin
 * sensores, el módulo lo dice y no dibuja series.
 */
export default function TelemetriaPanel() {
  const activeRedId = useActiveNetworkId();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const { data: redes } = useRedes();
  const nombreRed = redes?.find((r) => r.id === activeRedId)?.nombre ?? "";
  const { data, isLoading, error } = useTelemetria(activeRedId);

  const ordenados = useMemo(
    () =>
      [...(data?.sensores ?? [])].sort(
        (a, b) => PRIORIDAD[a.estado] - PRIORIDAD[b.estado] || a.nodo_id.localeCompare(b.nodo_id)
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

  const fuera = ordenados.filter((s) => s.estado === "bajo" || s.estado === "alto").length;
  const sinConexion = ordenados.filter((s) => s.estado === "sin_conexion").length;

  return (
    <ModulePanel title={`Telemetría · ${nombreRed}`} width={760}>
      {data.sin_datos ? (
        <div className="flex max-w-[62ch] flex-col gap-2 py-2">
          <h3 className="flex items-center gap-2 text-lg font-bold">
            <IconoHidraulico nombre="sensor" size={22} className="text-fg-muted" />
            Sin datos de sensores
          </h3>
          <p className="text-fg-muted">
            Esta red no tiene lecturas de telemetría en las últimas 24 horas, así que no hay tarjetas que mostrar. El
            módulo nunca dibuja series simuladas como si fueran mediciones.
          </p>
          <p className="text-fg-muted">
            Las lecturas llegan por el conector SCADA o por la ingesta HTTP (<span className="font-mono">POST /api/v1/telemetria/ingesta</span>).
            Mientras tanto, la presión y la demanda de la última simulación están en el centro de operaciones, rotuladas
            como simulación.
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-fg-muted" aria-live="polite">
            {ordenados.length} {ordenados.length === 1 ? "sensor" : "sensores"} · últimas 24 horas
            {fuera > 0 && (
              <span className="font-bold text-status-alarm">
                {" "}
                · <span aria-hidden>■ </span>
                {fuera} fuera de banda
              </span>
            )}
            {sinConexion > 0 && <span> · {sinConexion} sin conexión</span>}
          </p>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(230px,1fr))] gap-3">
            {ordenados.map((s) => (
              <TarjetaSensor
                key={`${s.nodo_id}-${s.tipo}`}
                sensor={s}
                horas={data.horas}
                onIr={s.lon != null && s.lat != null ? () => setMapFocusTarget({ center: [s.lon as number, s.lat as number], zoom: 17 }) : undefined}
              />
            ))}
          </div>
        </div>
      )}
    </ModulePanel>
  );
}
