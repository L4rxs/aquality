// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Play, Pause, SkipBack, SkipForward } from "lucide-react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import { hoyColombia, partesColombia } from "@/lib/format";

const MINUTOS_DIA = 1440;
const PASO_REPRODUCCION_MIN = 10;
const INTERVALO_REPRODUCCION_MS = 400;

const hoyLocal = () => hoyColombia(); // YYYY-MM-DD en hora de Colombia
const minutosAhora = () => partesColombia(new Date()).minuto;

const hhmm = (minutos: number) => {
  const m = Math.min(MINUTOS_DIA, Math.max(0, Math.round(minutos)));
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};

const HORAS = [0, 3, 6, 9, 12, 15, 18, 21, 24];

/**
 * Línea de tiempo del día, acoplada al borde inferior de la vista de mapa.
 * Mueve la hora de simulación: el mapa, las alarmas y los conteos reflejan ese instante.
 * La hora es la local del puesto (hora de Colombia, COT).
 */
export default function MapTimeline() {
  const { simulationDate, simulationHour, setSimulationDate, setSimulationHour } = useScenarioStore();
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  const [reproduciendo, setReproduciendo] = useState(false);

  // Reproducción: avanza la hora hasta el final del día y se detiene
  useEffect(() => {
    if (!reproduciendo) return;
    const id = setInterval(() => {
      const actual = useScenarioStore.getState().simulationHour;
      if (actual >= MINUTOS_DIA) {
        setReproduciendo(false);
        return;
      }
      setSimulationHour(Math.min(MINUTOS_DIA, actual + PASO_REPRODUCCION_MIN));
    }, INTERVALO_REPRODUCCION_MS);
    return () => clearInterval(id);
  }, [reproduciendo, setSimulationHour]);

  // Alarmas ocurridas en la fecha mostrada, en su minuto del día
  const marcas = useMemo(() => {
    if (!anomalias) return [];
    return anomalias
      .map((a) => {
        const { fecha, minuto } = partesColombia(a.creada_en);
        return {
          id: a.id,
          severidad: a.severidad,
          fecha,
          minuto,
          titulo: `${hhmm(minuto)} · ${a.nodo_id}`,
        };
      })
      .filter((m) => m.fecha === simulationDate);
  }, [anomalias, simulationDate]);

  const irAhora = () => {
    setReproduciendo(false);
    setSimulationDate(hoyLocal());
    setSimulationHour(minutosAhora());
  };

  const paso = (delta: number) => {
    setReproduciendo(false);
    setSimulationHour(Math.min(MINUTOS_DIA, Math.max(0, simulationHour + delta)));
  };

  const alternarReproduccion = () => {
    // Al final del día, reproducir de nuevo empieza desde las 00:00
    if (!reproduciendo && simulationHour >= MINUTOS_DIA) setSimulationHour(0);
    setReproduciendo((v) => !v);
  };

  const pct = (simulationHour / MINUTOS_DIA) * 100;
  const ctrl =
    "grid h-11 w-11 place-items-center rounded-md border border-line-strong text-fg transition-colors hover:border-fg-subtle";

  return (
    <footer
      aria-label="Línea de tiempo"
      className="absolute inset-x-0 bottom-0 z-30 flex h-24 items-stretch border-t border-line bg-surface-card text-[15px] text-fg select-none"
    >
      <div className="flex shrink-0 items-center gap-3 border-r border-line px-4">
        <div className="flex gap-1">
          <button type="button" onClick={() => paso(-60)} aria-label="Retroceder una hora" title="Retroceder una hora" className={ctrl}>
            <SkipBack className="h-4 w-4" aria-hidden />
          </button>
          <button
            type="button"
            onClick={alternarReproduccion}
            aria-label={reproduciendo ? "Pausar" : "Reproducir el día"}
            title={reproduciendo ? "Pausar" : "Reproducir el día"}
            className="grid h-11 w-11 place-items-center rounded-md bg-fg text-surface-base transition-colors hover:bg-fg/90"
          >
            {reproduciendo ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
          </button>
          <button type="button" onClick={() => paso(60)} aria-label="Avanzar una hora" title="Avanzar una hora" className={ctrl}>
            <SkipForward className="h-4 w-4" aria-hidden />
          </button>
        </div>
        <div>
          <div className="metric-value text-[26px] leading-none font-bold">
            <span data-variable-visual>{hhmm(simulationHour)}</span> <span className="text-[13px] font-medium text-fg-muted">COT</span>
          </div>
          <input
            type="date"
            value={simulationDate}
            onChange={(e) => e.target.value && setSimulationDate(e.target.value)}
            aria-label="Fecha de simulación"
            data-variable-visual
            className="mt-1 rounded-sm bg-transparent text-sm text-fg-muted [color-scheme:dark]"
          />
        </div>
      </div>

      <div className="min-w-0 flex-1 px-5 pt-3">
        <div className="relative h-11">
          {/* Pista y tramo transcurrido */}
          <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 bg-surface-raised">
            <div className="h-full bg-line-strong" style={{ width: `${pct}%` }} />
          </div>

          {/* Alarmas del día, en su hora */}
          {marcas.map((m) =>
            m.severidad === "critical" ? (
              <span
                key={m.id}
                title={m.titulo}
                className="absolute top-0.5 h-3 w-3 -translate-x-1/2 bg-status-alarm"
                style={{ left: `${(m.minuto / MINUTOS_DIA) * 100}%` }}
              />
            ) : m.severidad === "warning" ? (
              <span
                key={m.id}
                title={m.titulo}
                className="absolute top-0 -translate-x-1/2 text-[13px] leading-none text-status-warning"
                style={{ left: `${(m.minuto / MINUTOS_DIA) * 100}%` }}
              >
                ▲
              </span>
            ) : (
              <span
                key={m.id}
                title={m.titulo}
                className="absolute top-1 h-2.5 w-2.5 -translate-x-1/2 border border-fg-muted"
                style={{ left: `${(m.minuto / MINUTOS_DIA) * 100}%` }}
              />
            )
          )}

          {/* Cursor de tiempo */}
          <div className="pointer-events-none absolute inset-y-1 w-[3px] -translate-x-1/2 bg-fg" style={{ left: `${pct}%` }} aria-hidden />

          {/* Control real: un deslizador nativo, accesible con teclado */}
          <input
            type="range"
            min={0}
            max={MINUTOS_DIA}
            step={5}
            value={simulationHour}
            onChange={(e) => {
              setReproduciendo(false);
              setSimulationHour(Number(e.target.value));
            }}
            aria-label="Hora de simulación"
            aria-valuetext={`${hhmm(simulationHour)} hora de Colombia`}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </div>
        <div className="metric-value relative mt-1 h-5 text-[13px] text-fg-subtle" aria-hidden>
          {HORAS.map((h) => (
            <span
              key={h}
              className={`absolute ${h === 0 ? "" : h === 24 ? "-translate-x-full" : "-translate-x-1/2"}`}
              style={{ left: `${(h / 24) * 100}%` }}
            >
              {String(h).padStart(2, "0")}:00
            </span>
          ))}
        </div>
      </div>

      <div className="flex shrink-0 items-center border-l border-line px-4">
        <button
          type="button"
          onClick={irAhora}
          className="h-11 rounded-md border border-line-strong px-4 font-semibold whitespace-nowrap transition-colors hover:border-fg-subtle"
        >
          Ir a ahora
        </button>
      </div>
    </footer>
  );
}
