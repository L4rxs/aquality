"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useScenarioStore } from "@/store/scenarioStore";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useAnomalias, type Anomalia } from "@/hooks/useAnomalias";
import { estadoDePresion } from "@/lib/maplibre/styles";
import { useUmbralesPresion } from "@/hooks/useUmbralesPresion";
import { timeAgo } from "@/lib/format";

export const ALARM_PANEL_WIDTH = 320;

const TIPO_NOMBRE: Record<Anomalia["tipo"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
};

const PRIORIDAD: Record<Anomalia["severidad"], number> = { critical: 1, warning: 2, info: 3 };

type Conteo = { alarma: number; advertencia: number; normal: number };

/**
 * Panel izquierdo de la vista de mapa: alarmas vigentes (un clic lleva el mapa
 * al activo) y la leyenda de presión con el conteo de nodos cargados en la vista.
 */
export default function MapAlarmPanel() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const simulationDate = useScenarioStore((s) => s.simulationDate);
  const simulationHour = useScenarioStore((s) => s.simulationHour);
  const acks = useAlarmAckStore((s) => s.acks);
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  const { data: reglas, umbrales } = useUmbralesPresion(selectedNetworkId ?? 1);

  const [abierto, setAbierto] = useState(true);
  const [activa, setActiva] = useState<number | null>(null);
  const [conteo, setConteo] = useState<Conteo | null>(null);

  // Alarmas vigentes a la hora de la línea de tiempo, por prioridad y antigüedad
  const vigentes = useMemo(() => {
    if (!anomalias) return [];
    const simTime = new Date(`${simulationDate}T00:00:00`);
    simTime.setMinutes(simTime.getMinutes() + simulationHour);
    return anomalias
      .filter((a) => new Date(a.creada_en) <= simTime)
      .sort(
        (a, b) =>
          PRIORIDAD[a.severidad] - PRIORIDAD[b.severidad] ||
          new Date(b.creada_en).getTime() - new Date(a.creada_en).getTime()
      );
  }, [anomalias, simulationDate, simulationHour]);

  // El mapa cede el ancho del panel
  useEffect(() => {
    if (!mapInstance) return;
    mapInstance.easeTo({ padding: { left: abierto ? ALARM_PANEL_WIDTH : 0 }, duration: 300 });
    return () => {
      mapInstance.easeTo({ padding: { left: 0 }, duration: 300 });
    };
  }, [abierto, mapInstance]);

  // Conteo de nodos por estado de presión entre los cargados en la vista
  useEffect(() => {
    if (!mapInstance) return;
    const contar = () => {
      if (!mapInstance.getSource("nodos")) return;
      const vistos = new Set<string>();
      const c: Conteo = { alarma: 0, advertencia: 0, normal: 0 };
      for (const f of mapInstance.querySourceFeatures("nodos", { sourceLayer: "mvt_nodos" })) {
        const p = f.properties ?? {};
        const tipo = String(p.tipo ?? p.type ?? "junction").toLowerCase();
        if (tipo !== "junction") continue;
        if (selectedNetworkId !== null && Number(p.municipio_id) !== selectedNetworkId) continue;
        const key = String(p.id ?? f.id);
        if (vistos.has(key)) continue;
        vistos.add(key);
        const crudo = p.presion_prom ?? p.presion_actual;
        const estado = estadoDePresion(crudo == null ? null : Number(crudo), umbrales);
        c[estado] += 1;
      }
      setConteo(c);
    };
    mapInstance.on("idle", contar);
    return () => {
      mapInstance.off("idle", contar);
    };
  }, [mapInstance, selectedNetworkId, umbrales]);

  const irA = (a: Anomalia) => {
    setActiva(a.id);
    if (a.lon != null && a.lat != null) {
      mapInstance?.flyTo({ center: [a.lon, a.lat], zoom: 16, duration: 1200 });
    }
  };

  if (!abierto) {
    return (
      <button
        type="button"
        onClick={() => setAbierto(true)}
        aria-label="Mostrar el panel de alarmas"
        className="absolute top-[72px] left-0 z-30 flex h-11 items-center gap-2 rounded-r-md border border-l-0 border-line bg-surface-card pr-2 pl-3 text-[15px] font-semibold text-fg"
      >
        Alarmas
        <span className="tabular-nums">{vigentes.length}</span>
        <ChevronRight className="h-4 w-4 text-fg-muted" aria-hidden />
      </button>
    );
  }

  return (
    <aside
      aria-label="Alarmas en el mapa"
      className="absolute top-14 bottom-24 left-0 z-30 flex flex-col border-r border-line bg-surface-card text-[15px] text-fg"
      style={{ width: ALARM_PANEL_WIDTH }}
    >
      <div className="flex items-center justify-between py-1.5 pr-1.5 pl-4">
        <h2 className="text-[17px] font-bold">Alarmas en el mapa</h2>
        <div className="flex items-center">
          <Link href="/stumpy" className="rounded-sm px-2 py-1 text-sm text-steel hover:underline">
            Ver detalle
          </Link>
          <button
            type="button"
            onClick={() => setAbierto(false)}
            aria-label="Ocultar el panel de alarmas"
            className="grid h-11 w-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {vigentes.length === 0 ? (
          <p className="px-4 py-3 text-fg-muted">
            Sin alarmas a esta hora. Mueve la línea de tiempo para ver las de otro momento del día.
          </p>
        ) : (
          <ul>
            {vigentes.map((a) => {
              const reconocida = !!acks[a.id];
              const sel = activa === a.id;
              const badge =
                a.severidad === "critical"
                  ? "bg-status-alarm text-surface-base"
                  : a.severidad === "warning"
                    ? "border-2 border-status-warning text-status-warning"
                    : "border border-line-strong text-fg-muted";
              return (
                <li key={a.id} className="border-t border-surface-raised">
                  <button
                    type="button"
                    onClick={() => irA(a)}
                    aria-pressed={sel}
                    className={`grid w-full grid-cols-[32px_minmax(0,1fr)_auto] items-center gap-x-3 px-4 py-2.5 text-left transition-colors ${
                      sel ? "bg-line" : "hover:bg-surface-raised"
                    } ${reconocida ? "text-fg-muted" : ""}`}
                  >
                    <span
                      className={`grid h-8 w-8 place-items-center font-bold tabular-nums ${badge} ${
                        !reconocida && a.severidad !== "info" ? "alarm-unack" : ""
                      }`}
                      aria-hidden
                    >
                      {PRIORIDAD[a.severidad]}
                    </span>
                    <span className="min-w-0">
                      <span className={`block text-fg ${reconocida ? "font-semibold" : "font-bold"}`}>
                        {TIPO_NOMBRE[a.tipo] ?? a.tipo}
                      </span>
                      <span className="block truncate font-mono text-[13px] text-fg-muted">{a.nodo_id}</span>
                    </span>
                    <span className="text-right text-[13px] text-fg-muted">
                      {reconocida ? "Reconocida" : timeAgo(a.creada_en).replace("hace ", "")}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="border-t border-line px-4 py-3.5">
        <h3 className="mb-2 font-bold">Presión en nodos</h3>
        <div className="grid grid-cols-[22px_minmax(0,1fr)_auto] items-center gap-y-2 text-sm">
          <span className="h-3.5 w-3.5 bg-status-alarm" aria-hidden />
          <span title={reglas ? `${reglas.minima.regla ?? ""} ${reglas.minima.nota}`.trim() : undefined}>
            {umbrales.minima == null ? "Bajo el mínimo: sin regla para esta red" : `Menor de ${umbrales.minima} mca`}
          </span>
          <span className="font-bold tabular-nums">{conteo ? conteo.alarma : "–"}</span>

          <span className="text-[15px] leading-none text-status-warning" aria-hidden>▲</span>
          <span title={reglas ? `${reglas.maxima.regla ?? ""} ${reglas.maxima.nota}`.trim() : undefined}>
            {umbrales.maxima == null ? "Sobre el máximo: sin regla" : `Mayor de ${umbrales.maxima} mca (estática máx.)`}
          </span>
          <span className="font-bold tabular-nums">{conteo ? conteo.advertencia : "–"}</span>

          <span className="ml-[3px] h-2 w-2 rounded-full bg-fg-subtle" aria-hidden />
          <span className="text-fg-muted">Normal (sin color)</span>
          <span className="text-fg-muted tabular-nums">{conteo ? conteo.normal : "–"}</span>
        </div>
        <p className="mt-2 text-[13px] text-fg-subtle">
          Conteo de los nodos cargados en la vista actual. Umbrales de las reglas normativas (Res. 0330, Art. 61 y 62).
        </p>
      </div>
    </aside>
  );
}
