// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Play, Pause, SkipBack, SkipForward } from "lucide-react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useAnomalies } from "@/hooks/useAnomalies";
import { colombiaToday, colombiaParts } from "@/lib/format";

const DAY_MINUTES = 1440;
const PLAYBACK_STEP_MIN = 10;
const PLAYBACK_INTERVAL_MS = 400;

const localToday = () => colombiaToday(); // YYYY-MM-DD in Colombia time
const nowMinutes = () => colombiaParts(new Date()).minute;

const hhmm = (minutes: number) => {
  const m = Math.min(DAY_MINUTES, Math.max(0, Math.round(minutes)));
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};

const HOURS = [0, 3, 6, 9, 12, 15, 18, 21, 24];

/**
 * Timeline of the day, docked to the bottom edge of the map view. It moves the simulation time: the
 * map, the alarms and the counts reflect that instant. The time is the local one of the workstation
 * (Colombia time, COT).
 */
export default function MapTimeline() {
  const { simulationDate, simulationHour, setSimulationDate, setSimulationHour } = useScenarioStore();
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const { data: anomalies } = useAnomalies(selectedNetworkId);
  const [playing, setPlaying] = useState(false);

  // Playback: moves the time forward until the end of the day and stops
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      const current = useScenarioStore.getState().simulationHour;
      if (current >= DAY_MINUTES) {
        setPlaying(false);
        return;
      }
      setSimulationHour(Math.min(DAY_MINUTES, current + PLAYBACK_STEP_MIN));
    }, PLAYBACK_INTERVAL_MS);
    return () => clearInterval(id);
  }, [playing, setSimulationHour]);

  // Alarms that happened on the date shown, at their minute of the day
  const marks = useMemo(() => {
    if (!anomalies) return [];
    return anomalies
      .map((a) => {
        const { date, minute } = colombiaParts(a.created_at);
        return {
          id: a.id,
          severity: a.severity,
          date,
          minute,
          title: `${hhmm(minute)} · ${a.node_id}`,
        };
      })
      .filter((m) => m.date === simulationDate);
  }, [anomalies, simulationDate]);

  const goNow = () => {
    setPlaying(false);
    setSimulationDate(localToday());
    setSimulationHour(nowMinutes());
  };

  const step = (delta: number) => {
    setPlaying(false);
    setSimulationHour(Math.min(DAY_MINUTES, Math.max(0, simulationHour + delta)));
  };

  const togglePlayback = () => {
    // At the end of the day, playing again starts from 00:00
    if (!playing && simulationHour >= DAY_MINUTES) setSimulationHour(0);
    setPlaying((v) => !v);
  };

  const pct = (simulationHour / DAY_MINUTES) * 100;
  const ctrl =
    "grid h-11 w-11 place-items-center rounded-md border border-line-strong text-fg transition-colors hover:border-fg-subtle";

  return (
    <footer
      aria-label="Línea de tiempo"
      className="absolute inset-x-0 bottom-0 z-30 flex h-24 items-stretch border-t border-line bg-surface-card text-[15px] text-fg select-none"
    >
      <div className="flex shrink-0 items-center gap-3 border-r border-line px-4 max-sm:gap-2 max-sm:border-r-0 max-sm:px-3">
        <div className="flex gap-1">
          <button type="button" onClick={() => step(-60)} aria-label="Retroceder una hora" title="Retroceder una hora" className={ctrl}>
            <SkipBack className="h-4 w-4" aria-hidden />
          </button>
          <button
            type="button"
            onClick={togglePlayback}
            aria-label={playing ? "Pausar" : "Reproducir el día"}
            title={playing ? "Pausar" : "Reproducir el día"}
            className="grid h-11 w-11 place-items-center rounded-md bg-fg text-surface-base transition-colors hover:bg-fg/90"
          >
            {playing ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
          </button>
          <button type="button" onClick={() => step(60)} aria-label="Avanzar una hora" title="Avanzar una hora" className={ctrl}>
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

      {/* E0e: a phone leaves it no width (the hours overlapped); there the buttons move the hour */}
      <div className="min-w-0 flex-1 px-5 pt-3 max-sm:hidden">
        <div className="relative h-11">
          {/* Track and elapsed stretch */}
          <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 bg-surface-raised">
            <div className="h-full bg-line-strong" style={{ width: `${pct}%` }} />
          </div>

          {/* Alarms of the day, at their time */}
          {marks.map((m) =>
            m.severity === "critical" ? (
              <span
                key={m.id}
                title={m.title}
                className="absolute top-0.5 h-3 w-3 -translate-x-1/2 bg-status-alarm"
                style={{ left: `${(m.minute / DAY_MINUTES) * 100}%` }}
              />
            ) : m.severity === "warning" ? (
              <span
                key={m.id}
                title={m.title}
                className="absolute top-0 -translate-x-1/2 text-[13px] leading-none text-status-warning"
                style={{ left: `${(m.minute / DAY_MINUTES) * 100}%` }}
              >
                ▲
              </span>
            ) : (
              <span
                key={m.id}
                title={m.title}
                className="absolute top-1 h-2.5 w-2.5 -translate-x-1/2 border border-fg-muted"
                style={{ left: `${(m.minute / DAY_MINUTES) * 100}%` }}
              />
            )
          )}

          {/* Time cursor */}
          <div className="pointer-events-none absolute inset-y-1 w-[3px] -translate-x-1/2 bg-fg" style={{ left: `${pct}%` }} aria-hidden />

          {/* Real control: a native slider, accessible with the keyboard */}
          <input
            type="range"
            min={0}
            max={DAY_MINUTES}
            step={5}
            value={simulationHour}
            onChange={(e) => {
              setPlaying(false);
              setSimulationHour(Number(e.target.value));
            }}
            aria-label="Hora de simulación"
            aria-valuetext={`${hhmm(simulationHour)} hora de Colombia`}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </div>
        <div className="metric-value relative mt-1 h-5 text-[13px] text-fg-subtle" aria-hidden>
          {HOURS.map((h) => (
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

      <div className="ml-auto flex shrink-0 items-center border-l border-line px-4 max-sm:border-l-0 max-sm:pr-3 max-sm:pl-0">
        <button
          type="button"
          onClick={goNow}
          className="h-11 rounded-md border border-line-strong px-4 font-semibold whitespace-nowrap transition-colors hover:border-fg-subtle max-sm:px-2.5"
        >
          <span className="max-sm:sr-only">Ir a </span>
          <span className="max-sm:first-letter:uppercase max-sm:inline-block">ahora</span>
        </button>
      </div>
    </footer>
  );
}
