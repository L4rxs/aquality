// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useScenarioStore } from "@/store/scenarioStore";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useAnomalies, type Anomaly } from "@/hooks/useAnomalies";
import { usePressureThresholds } from "@/hooks/usePressureThresholds";
import { usePressureStatus, type PressureAlert, type PressureSummary } from "@/hooks/usePressureStatus";
import { fmtDateTime, fmtInt, fmtNum, timeAgo, colombiaInstant } from "@/lib/format";
import { alertTypeName } from "@/hooks/useActiveAlerts";

export const ALARM_PANEL_WIDTH = 320;

const TYPE_BY_NAME: Record<Anomaly["type"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
  caudal_nocturno_alto: "Caudal nocturno alto",
  residuo_persistente: "Posible fuga por diferencia con el modelo",
};

const PRIORITY: Record<Anomaly["severity"], number> = { critical: 1, warning: 2, info: 3 };

const PRESSURE_TYPE: Record<PressureAlert["type"], string> = {
  presion_baja: "Presión bajo la mínima",
  presion_alta: "Presión sobre la máxima",
};

/** "17 de 1.585 nodos", "0 nodos" or "Sin regla". */
/** Thresholds of the chosen network; without a network, none (never those of another network). */
function thresholdsStatus(
  networkId: number | null,
  rules: { minimum: { value: number | null }; maximum: { value: number | null } } | undefined
): { minimum: number | null; maximum: number | null } {
  if (networkId == null || !rules) return { minimum: null, maximum: null };
  return { minimum: rules.minimum.value, maximum: rules.maximum.value };
}

function countText(r: PressureSummary | undefined): string {
  if (!r) return "–";
  if (r.without_rule || r.count == null) return "Sin regla";
  return r.evaluated != null ? `${fmtInt(r.count)} de ${fmtInt(r.evaluated)}` : fmtInt(r.count);
}

/**
 * Left panel of the map view: active alarms (one click takes the map to the asset) and the pressure
 * legend.
 *
 * Step 0 of F9: the legend and the pressure alerts come from a single source
 * (`/network-elements/pressure-status`: grouped alerts of the last simulation and thresholds of
 * audit_rules), the same one that marks the nodes on the map and the counter of the top bar. It
 * used to count a pressure that the tiles do not bring (always 0) and only listed the AI alerts.
 */
export default function MapAlarmPanel() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const simulationDate = useScenarioStore((s) => s.simulationDate);
  const simulationHour = useScenarioStore((s) => s.simulationHour);
  const acks = useAlarmAckStore((s) => s.acks);
  const { data: anomalies } = useAnomalies(selectedNetworkId);
  // Only for the name of the rule in the help; the values come from the status
  const { data: rules } = usePressureThresholds(selectedNetworkId);
  const thresholds = thresholdsStatus(selectedNetworkId, rules);
  const { data: status, isError: errorStatus } = usePressureStatus(selectedNetworkId);

  const [open, setOpen] = useState(true);
  const [isActive, setActive] = useState<number | null>(null);

  // Alarms active at the timeline hour, by priority and age
  const current = useMemo(() => {
    if (!anomalies) return [];
    const simTime = colombiaInstant(simulationDate, simulationHour);
    return anomalies
      .filter((a) => new Date(a.created_at) <= simTime)
      .sort(
        (a, b) =>
          PRIORITY[a.severity] - PRIORITY[b.severity] ||
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );
  }, [anomalies, simulationDate, simulationHour]);

  // The map gives way to the width of the panel
  useEffect(() => {
    if (!mapInstance) return;
    mapInstance.easeTo({ padding: { left: open ? ALARM_PANEL_WIDTH : 0 }, duration: 300 });
    return () => {
      mapInstance.easeTo({ padding: { left: 0 }, duration: 300 });
    };
  }, [open, mapInstance]);

  const pressureAlerts = status?.alerts ?? [];
  const currentTotal = current.length + pressureAlerts.length;

  // Pressure alert: the map goes to the worst node
  const goToWorst = (a: PressureAlert) => {
    const worst = a.worst[0];
    if (!worst || !status) return;
    const list = a.type === "presion_baja" ? status.below_minimum.nodes : status.above_maximum.nodes;
    if (!list.some((n) => n.node_id === worst.node_id)) return;
    useMapStore.getState().selectElement({ id: worst.node_id, type: "nodo", properties: { id: worst.node_id } });
  };

  const goTo = (a: Anomaly) => {
    setActive(a.id);
    if (a.lon != null && a.lat != null) {
      mapInstance?.flyTo({ center: [a.lon, a.lat], zoom: 16, duration: 1200 });
    }
  };

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Mostrar el panel de alarmas"
        className="absolute top-[72px] left-0 z-30 flex h-11 items-center gap-2 rounded-r-md border border-l-0 border-line bg-surface-card pr-2 pl-3 text-[15px] font-semibold text-fg"
      >
        Alarmas
        <span className="tabular-nums">{currentTotal}</span>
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
            onClick={() => setOpen(false)}
            aria-label="Ocultar el panel de alarmas"
            className="grid h-11 w-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* Pressure alerts of the last simulation (result of the model, not a measurement) */}
        {pressureAlerts.length > 0 && (
          <ul aria-label="Alertas de presión de la simulación" data-testid="alertas-presion">
            {pressureAlerts.map((a) => (
              <li key={`p-${a.id}`} className="border-t border-surface-raised">
                <button
                  type="button"
                  onClick={() => goToWorst(a)}
                  className="grid w-full grid-cols-[32px_minmax(0,1fr)] items-start gap-x-3 px-4 py-2.5 text-left hover:bg-surface-raised"
                >
                  <span
                    className={`grid h-8 w-8 place-items-center font-bold ${
                      a.type === "presion_baja" ? "bg-status-alarm text-surface-base" : "border-2 border-status-warning text-status-warning"
                    }`}
                    aria-hidden
                  >
                    {a.type === "presion_baja" ? "■" : "▲"}
                  </span>
                  <span className="min-w-0">
                    <span className="block font-bold text-fg">
                      {PRESSURE_TYPE[a.type]}: {a.affected_nodes != null ? fmtInt(a.affected_nodes) : "Sin datos"} nodos
                    </span>
                    <span className="block text-[13px] text-fg-muted" data-variable-visual>
                      Simulación{a.period ? ` ${fmtDateTime(a.period.start)} a ${fmtDateTime(a.period.end)}` : ""}.
                      Peores:{" "}
                      <span className="font-mono">
                        {a.worst.map((n) => `${n.node_id} (${fmtNum(n.pressure_mwc, 1)} mca)`).join(", ")}
                      </span>
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {currentTotal === 0 ? (
          <p className="px-4 py-3 text-fg-muted">
            {errorStatus
              ? "No se pudo consultar el estado de presión de la red."
              : "Sin alarmas a esta hora. Mueve la línea de tiempo para ver las de otro momento del día."}
          </p>
        ) : current.length === 0 ? null : (
          <ul>
            {current.map((a) => {
              const acknowledged = !!acks[a.id];
              const sel = isActive === a.id;
              const badge =
                a.severity === "critical"
                  ? "bg-status-alarm text-surface-base"
                  : a.severity === "warning"
                    ? "border-2 border-status-warning text-status-warning"
                    : "border border-line-strong text-fg-muted";
              return (
                <li key={a.id} className="border-t border-surface-raised">
                  <button
                    type="button"
                    onClick={() => goTo(a)}
                    aria-pressed={sel}
                    className={`grid w-full grid-cols-[32px_minmax(0,1fr)_auto] items-center gap-x-3 px-4 py-2.5 text-left transition-colors ${
                      sel ? "bg-line" : "hover:bg-surface-raised"
                    } ${acknowledged ? "text-fg-muted" : ""}`}
                  >
                    <span
                      className={`grid h-8 w-8 place-items-center font-bold tabular-nums ${badge} ${
                        !acknowledged && a.severity !== "info" ? "alarm-unack" : ""
                      }`}
                      aria-hidden
                    >
                      {PRIORITY[a.severity]}
                    </span>
                    <span className="min-w-0">
                      <span className={`block text-fg ${acknowledged ? "font-semibold" : "font-bold"}`}>
                        {TYPE_BY_NAME[a.type] ?? alertTypeName(a.type)}
                      </span>
                      <span className="block truncate font-mono text-[13px] text-fg-muted">{a.node_id}</span>
                    </span>
                    <span className="text-right text-[13px] text-fg-muted">
                      {acknowledged ? "Reconocida" : timeAgo(a.created_at).replace("hace ", "")}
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
          <span title={rules ? `${rules.minimum.rule ?? ""} ${rules.minimum.note}`.trim() : undefined}>
            {thresholds.minimum == null ? "Bajo el mínimo: sin regla para esta red" : `Menor de ${fmtNum(thresholds.minimum, 1)} mca`}
          </span>
          <span className="font-bold tabular-nums" data-testid="conteo-bajo-minimo">{countText(status?.below_minimum)}</span>

          <span className="text-[15px] leading-none text-status-warning" aria-hidden>▲</span>
          <span title={rules ? `${rules.maximum.rule ?? ""} ${rules.maximum.note}`.trim() : undefined}>
            {thresholds.maximum == null ? "Sobre el máximo: sin regla" : `Mayor de ${fmtNum(thresholds.maximum, 1)} mca (estática máx.)`}
          </span>
          <span className="font-bold tabular-nums" data-testid="conteo-sobre-maximo">{countText(status?.above_maximum)}</span>
        </div>
        {(status?.below_minimum.nodes_match === false || status?.above_maximum.nodes_match === false) && (
          <p className="mt-2 text-[13px] font-semibold text-status-warning" role="status">
            ▲ Los resultados de la simulación cambiaron después de la alerta: el mapa marca los nodos de los resultados
            actuales y el conteo es el de la alerta. Se corrige con la próxima simulación.
          </p>
        )}
        <p className="mt-2 text-[13px] text-fg-subtle">
          {selectedNetworkId == null
            ? "Elija una red para ver su estado de presión."
            : "Nodos de consumo de toda la red en la última simulación (24 h), con los umbrales de las reglas normativas (Res. 0330, Art. 61 y 62). Es el resultado del modelo, no una medición; los mismos nodos se marcan en el mapa."}
        </p>
      </div>
    </aside>
  );
}
