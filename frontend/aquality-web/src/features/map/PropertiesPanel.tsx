// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect } from "react";
import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { X } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useAnomalies } from "@/hooks/useAnomalies";
import RangeIndicator from "@/components/scada/RangeIndicator";
import ConfidenceNode from "@/features/confidence/NodeConfidence";
import { pressureStatusOf } from "@/lib/maplibre/styles";
import { usePressureThresholds } from "@/hooks/usePressureThresholds";
import { fmtHour, fmtNum, timeAgo } from "@/lib/format";
import { alertTypeName } from "@/hooks/useActiveAlerts";

const NodeChartsCarousel = dynamic(() => import("./NodeChartsCarousel"), { ssr: false });

export const INSPECTOR_WIDTH = 340;

const NODE_TYPE: Record<string, string> = {
  junction: "Nodo de consumo",
  tank: "Tanque",
  reservoir: "Captación",
  pump: "Estación de bombeo",
  valve: "Válvula",
};

const ANOMALY_TYPE: Record<string, string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
};

/** Number of a property of the asset, or null if it is missing or not numeric. */
function num(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

// Data row: if the value is missing it says so, it is never filled with an invented number.
function DataRow({ label, value }: { label: string; value: string | null }) {
  return (
    <>
      <dt className="border-b border-surface-raised py-1.5 text-fg-muted">{label}</dt>
      <dd className={`metric-value border-b border-surface-raised py-1.5 text-right ${value === null ? "text-fg-subtle" : ""}`}>
        {value ?? "Sin dato"}
      </dd>
    </>
  );
}

/**
 * Inspector of the selected asset, docked to the right edge. It is not modal: the map stays visible
 * and another asset can be selected without closing it.
 */
export default function PropertiesPanel() {
  const { selectedElement, selectElement, selectedNetworkId } = useMapStore();
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const acks = useAlarmAckStore((s) => s.acks);
  const acknowledge = useAlarmAckStore((s) => s.acknowledge);
  const { data: anomalies } = useAnomalies(selectedNetworkId);
  const { thresholds } = usePressureThresholds(selectedNetworkId);
  const router = useRouter();
  const pathname = usePathname();

  const isOpen = selectedElement !== null;

  // The map gives way to the width of the inspector so the asset is not covered
  useEffect(() => {
    if (!mapInstance) return;
    mapInstance.easeTo({ padding: { right: isOpen ? INSPECTOR_WIDTH : 0 }, duration: 300 });
  }, [isOpen, mapInstance]);

  // Escape closes the inspector
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") selectElement(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, selectElement]);

  if (!selectedElement) return null;

  const { id, type, properties } = selectedElement;
  const isNode = type === "nodo";
  const rawType = String(properties.type ?? "junction").toLowerCase();
  const isConsumption = isNode && rawType === "junction";
  const subtitle = isNode ? NODE_TYPE[rawType] ?? "Nodo de red" : "Tubería de distribución";

  const pressure = num(properties.current_pressure ?? properties.avg_pressure);
  // The tile sends the breaks of the pipe as `risk_score`. In the database 0 is the default of a pipe without records,
  // not "no breaks", so the row is only shown when there are some
  const breaks = num(properties.past_breaks ?? properties.risk_score);
  const anomaly = isNode ? anomalies?.find((a) => a.node_id === id) : undefined;
  const ackAt = anomaly ? acks[anomaly.id] : undefined;

  // Above the timeline in the map view; down to the edge in the other modules
  const bottom = pathname === "/map" ? 96 : 0;

  return (
    <aside
      data-testid="properties-panel"
      aria-label={`${subtitle} ${id}`}
      className="absolute top-14 right-0 z-40 flex flex-col border-l border-line bg-surface-card text-[15px] text-fg"
      style={{ width: INSPECTOR_WIDTH, bottom }}
    >
      <header className="flex items-start justify-between gap-2 border-b border-line py-3 pr-2 pl-4">
        <div className="min-w-0">
          <div className="text-sm text-fg-muted">{subtitle}</div>
          <h2 className="truncate font-mono text-lg font-semibold select-text">{id}</h2>
        </div>
        <button
          type="button"
          onClick={() => selectElement(null)}
          aria-label="Cerrar inspector"
          className="grid h-11 w-11 shrink-0 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </header>

      {anomaly && (
        <div
          className={`flex items-center gap-3 px-4 py-2.5 ${
            anomaly.severity === "critical"
              ? "bg-status-alarm text-surface-base"
              : "border-b border-status-warning text-status-warning"
          }`}
        >
          <div className="min-w-0 flex-1">
            <div className="font-bold">
              <span aria-hidden>{anomaly.severity === "critical" ? "■ " : "▲ "}</span>
              {ANOMALY_TYPE[anomaly.type] ?? alertTypeName(anomaly.type)}
              {ackAt ? ` · reconocida ${fmtHour(ackAt)}` : " · sin reconocer"}
            </div>
            <div className="text-sm">Desde las {fmtHour(anomaly.created_at)} · {timeAgo(anomaly.created_at)}</div>
          </div>
          {!ackAt && (
            <button
              type="button"
              onClick={() => acknowledge(anomaly.id)}
              className="h-11 shrink-0 rounded-md bg-surface-base px-3.5 font-bold text-fg"
            >
              Reconocer
            </button>
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-3.5 select-text">
        {anomaly && <p className="mb-4 text-fg-muted">{anomaly.description}</p>}

        {isConsumption && pressure !== null ? (
          <RangeIndicator
            label={properties.pressure_label ? String(properties.pressure_label) : "Presión actual"}
            display={fmtNum(pressure)}
            unit="mca"
            value={pressure}
            min={0}
            max={Math.max(60, thresholds.maximum ?? 0, pressure)}
            // Normal band = rules of the network (audit_rules); without a rule there is no band
            bandFrom={thresholds.minimum ?? Number.NEGATIVE_INFINITY}
            bandTo={thresholds.maximum ?? Number.POSITIVE_INFINITY}
            outOfBand={pressureStatusOf(pressure, thresholds) === "alarma" ? "alarm" : "warning"}
            outLabel={pressureStatusOf(pressure, thresholds) === "alarma" ? "baja" : "alta"}
            caption={
              thresholds.minimum == null && thresholds.maximum == null
                ? "sin regla de presión para esta red"
                : `normal ${thresholds.minimum != null ? `desde ${thresholds.minimum} mca` : ""}${
                    thresholds.minimum != null && thresholds.maximum != null ? " " : ""
                  }${thresholds.maximum != null ? `hasta ${thresholds.maximum} mca` : ""} · Res. 0330`
            }
          />
        ) : isConsumption ? (
          <p className="text-fg-muted">Este nodo no tiene lectura de presión.</p>
        ) : null}

        {isNode && <ConfidenceNode nodeId={id} />}
        <h3 className="mt-4 mb-1 font-bold">{isNode ? "Datos del nodo" : "Datos de la tubería"}</h3>
        <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4">
          {isNode ? (
            <>
              <DataRow label="Elevación" value={num(properties.elevation) !== null ? `${fmtNum(num(properties.elevation)!, 2)} m` : null} />
              <DataRow label="Demanda base" value={num(properties.base_demand) !== null ? `${fmtNum(num(properties.base_demand)!, 2)} L/s` : null} />
              {!isConsumption && (
                <DataRow label={properties.pressure_label ? String(properties.pressure_label) : "Presión"} value={pressure !== null ? `${fmtNum(pressure)} mca` : null} />
              )}
            </>
          ) : (
            <>
              <DataRow label="Diámetro" value={num(properties.diameter_mm) !== null ? `${fmtNum(num(properties.diameter_mm)!, 0)} mm` : null} />
              <DataRow
                label="Longitud"
                value={num(properties.length_m ?? properties.length) !== null ? `${fmtNum(num(properties.length_m ?? properties.length)!)} m` : null}
              />
              <DataRow label="Material" value={properties.material ? String(properties.material) : null} />
              <DataRow label="Año de instalación" value={properties.installation_year ? String(properties.installation_year) : null} />
              {breaks !== null && breaks > 0 && <DataRow label="Roturas históricas" value={fmtNum(breaks, 0)} />}
            </>
          )}
        </dl>

        {isConsumption && (
          <div className="mt-4 select-none">
            <h3 className="mb-1 font-bold">Series del nodo</h3>
            <NodeChartsCarousel nodeId={id} properties={properties} />
          </div>
        )}
      </div>

      <footer className="flex flex-col gap-2 border-t border-line px-4 py-3">
        {isNode ? (
          <button
            type="button"
            onClick={() => router.push(`/scenarios?elementId=${id}&type=${type}`)}
            className="h-12 rounded-md bg-fg font-bold text-surface-base transition-colors hover:bg-fg/90"
          >
            Crear escenario con este nodo
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => router.push(`/watermain?pipeId=${id}`)}
              className="h-12 rounded-md bg-fg font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Analizar el cierre de esta tubería
            </button>
            <button
              type="button"
              onClick={() => router.push(`/scenarios?elementId=${id}&type=${type}`)}
              className="h-11 rounded-md border border-line-strong font-semibold transition-colors hover:border-fg-subtle"
            >
              Crear escenario
            </button>
          </>
        )}
      </footer>
    </aside>
  );
}
