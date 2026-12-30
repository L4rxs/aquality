// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Series from "@/components/charts/Series";
import { BusyInline } from "@/components/status/Busy";
import { classifyAnalyticsError, useAnalyticsDetections, useNightFlow } from "@/hooks/useAnalytics";
import { NO_DATA, fmtNum } from "@/lib/format";
import { useMapStore } from "@/store/mapStore";

const DAY_OPTIONS = [30, 60, 90, 180];
const CONTROL_CLASS =
  "min-h-11 rounded-md border border-line-strong bg-surface-card px-2.5 text-[13px] text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg";
const BUTTON_CLASS =
  "min-h-11 cursor-pointer rounded-md border border-line-strong px-3.5 text-[13px] font-semibold text-fg transition-colors hover:bg-fg/5 disabled:cursor-not-allowed disabled:opacity-50";

function shortDay(iso: string): string {
  const parts = iso.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : iso;
}

type Props = {
  networkId: number | null;
};

/**
 * Measured minimum night flow panel (E1b/E1c2): strictly separate from simulated minimum demand.
 */
export default function NightFlowPanel({ networkId }: Props) {
  const router = useRouter();
  const selectElement = useMapStore((s) => s.selectElement);
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  const [days, setDays] = useState(90);
  const [chosenNode, setChosenNode] = useState<string>("");

  const nightQuery = useNightFlow(networkId, undefined, days);
  const sensors = useMemo(() => nightQuery.data?.sensors ?? [], [nightQuery.data?.sensors]);
  const activeNodeId = useMemo(() => {
    if (chosenNode && sensors.some((s) => s.node_id === chosenNode)) return chosenNode;
    return sensors[0]?.node_id ?? "";
  }, [chosenNode, sensors]);
  const activeSensor = useMemo(
    () => sensors.find((s) => s.node_id === activeNodeId) ?? null,
    [sensors, activeNodeId]
  );

  const detectionsQuery = useAnalyticsDetections(networkId, {
    method: "cusum_mnf",
    nodeId: activeNodeId || undefined,
    limit: 5,
  });

  const latestDetection = detectionsQuery.data?.detections?.[0] ?? null;

  const goToSensorOnMap = () => {
    if (networkId == null || !activeSensor) return;
    setNetworkId(networkId);
    selectElement({
      id: activeSensor.node_id,
      type: "nodo",
      properties: {
        id: activeSensor.node_id,
        type: "Sensor de caudal nocturno",
        description: activeSensor.is_over_limit
          ? "Suma acumulada sobre el límite: posible fuga por verificar en campo."
          : "Caudal mínimo nocturno medido por sensor.",
      },
    });
    router.push("/map");
  };

  if (networkId == null) {
    return (
      <p role="status" className="rounded-md border border-line-strong px-3 py-3 text-[13px] text-fg-muted">
        Elija una red para consultar el caudal nocturno medido.
      </p>
    );
  }

  const errInfo = nightQuery.isError ? classifyAnalyticsError(nightQuery.error) : null;
  const nights = activeSensor?.nights ?? [];
  const labelsX = nights.map((n) => shortDay(n.night));
  const lastCusum = [...nights].reverse().find((n) => n.cusum != null)?.cusum ?? null;
  const cusumH = nightQuery.data?.cusum_h ?? null;
  const unit = nightQuery.data?.unit ?? "L/s";

  return (
    <div className="flex flex-col gap-3 text-fg" data-testid="night-flow-panel">
      <div className="flex flex-wrap items-end justify-between gap-3 rounded-lg bg-surface-base px-4 py-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-[13px] text-fg-muted">
            Sensor de caudal
            <select
              value={activeNodeId}
              onChange={(e) => setChosenNode(e.target.value)}
              disabled={sensors.length === 0}
              className={`mt-1 block min-w-[180px] ${CONTROL_CLASS}`}
            >
              {sensors.length === 0 ? (
                <option value="">Sin sensores</option>
              ) : (
                sensors.map((s) => (
                  <option key={s.node_id} value={s.node_id}>
                    {s.node_id}
                  </option>
                ))
              )}
            </select>
          </label>
          <label className="text-[13px] text-fg-muted">
            Ventana
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className={`mt-1 block min-w-[140px] ${CONTROL_CLASS}`}
            >
              {DAY_OPTIONS.map((d) => (
                <option key={d} value={d}>
                  Últimas {d} noches
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {activeSensor && (
            <button type="button" onClick={goToSensorOnMap} className={BUTTON_CLASS}>
              Ver sensor en el mapa
            </button>
          )}
          <button type="button" onClick={() => void nightQuery.refetch()} className={BUTTON_CLASS}>
            Actualizar
          </button>
        </div>
      </div>

      <p className="text-[13px] text-fg-muted">
        Caudal mínimo nocturno medido por sensores de caudal (hora de Colombia). Es distinto de la demanda mínima simulada del modelo.
      </p>

      {nightQuery.data && !nightQuery.data.analytics_enabled && (
        <p role="status" className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          La analítica automática está apagada en esta instalación.
        </p>
      )}

      {nightQuery.isLoading && (
        <div className="flex items-center justify-center gap-2 rounded-lg bg-surface-base py-10 text-[13px] text-fg-muted" role="status">
          <BusyInline className="w-6 text-fg-muted" />
          Cargando caudal nocturno medido…
        </div>
      )}

      {!nightQuery.isLoading && errInfo?.kind === "forbidden" && (
        <p role="status" className="rounded-md border border-line-strong px-3 py-3 text-[13px] text-fg-muted">
          No tienes permiso para consultar el caudal nocturno de esta red.
        </p>
      )}

      {!nightQuery.isLoading && errInfo && errInfo.kind !== "forbidden" && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-status-alarm/40 bg-status-alarm/5 px-3 py-3 text-[13px]">
          <span className="text-status-alarm">
            <span aria-hidden>■ </span>
            No se pudo consultar el caudal nocturno: {errInfo.message}
          </span>
          <button type="button" onClick={() => void nightQuery.refetch()} className={BUTTON_CLASS}>
            Reintentar
          </button>
        </div>
      )}

      {!nightQuery.isLoading && !nightQuery.isError && sensors.length === 0 && (
        <div role="status" className="rounded-lg bg-surface-base px-4 py-8 text-center">
          <p className="text-sm font-bold text-fg">Sin datos de caudal nocturno</p>
          <p className="mt-1 text-[13px] text-fg-muted">
            {nightQuery.data?.message ?? "No hay sensores de caudal con lecturas registradas en esta red."}
          </p>
        </div>
      )}

      {!nightQuery.isLoading && !nightQuery.isError && activeSensor && (
        <>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded-lg bg-surface-base px-4 py-3">
              <h4 className="text-xs font-bold text-fg-muted">Línea base del sensor</h4>
              {activeSensor.baseline ? (
                <div className="mt-1.5 flex flex-col gap-1 text-[13px]">
                  <div className="tabular-nums">
                    Mediana: <span className="font-bold text-fg">{fmtNum(activeSensor.baseline.median, 2)} {unit}</span>{" "}
                    · Desviación robusta (σ): <span className="font-bold text-fg">{fmtNum(activeSensor.baseline.sigma, 2)} {unit}</span>
                  </div>
                  <div className="text-xs text-fg-muted tabular-nums">
                    {activeSensor.baseline.days} noches ({shortDay(activeSensor.baseline.since)} a {shortDay(activeSensor.baseline.until)})
                  </div>
                </div>
              ) : (
                <p className="mt-1.5 text-[13px] text-fg-muted">
                  {NO_DATA} · {activeSensor.message ?? "Faltan noches válidas para construir la línea base."}
                </p>
              )}
            </div>

            <div
              className={`rounded-lg px-4 py-3 ${
                activeSensor.is_over_limit
                  ? "border border-status-warning/50 bg-status-warning/5"
                  : "bg-surface-base"
              }`}
            >
              <h4 className="text-xs font-bold text-fg-muted">Suma acumulada (CUSUM)</h4>
              <div className="mt-1.5 flex flex-col gap-1 text-[13px]">
                <div className="tabular-nums">
                  Último valor:{" "}
                  <span className={`font-bold ${activeSensor.is_over_limit ? "text-status-warning" : "text-fg"}`}>
                    {activeSensor.is_over_limit && <span aria-hidden>▲ </span>}
                    {lastCusum == null ? NO_DATA : fmtNum(lastCusum, 2)}
                  </span>{" "}
                  · Límite h: <span className="font-bold text-fg">{cusumH == null ? NO_DATA : fmtNum(cusumH, 2)}</span>
                </div>
                <div className="text-xs text-fg-muted tabular-nums">
                  {activeSensor.is_over_limit == null
                    ? activeSensor.message ?? "Sin evaluar todavía."
                    : activeSensor.is_over_limit
                      ? `Sobre el límite desde ${activeSensor.first_day_over_limit ? shortDay(activeSensor.first_day_over_limit) : NO_DATA}: posible fuga por verificar en campo.`
                      : "Dentro del límite en la última evaluación."}
                </div>
                {latestDetection && (
                  <div className="text-xs text-fg-muted tabular-nums">
                    Última detección guardada: {shortDay(latestDetection.day)} · k={fmtNum(latestDetection.parameters.k, 2)}
                  </div>
                )}
              </div>
            </div>
          </div>

          {nights.length === 0 ? (
            <p role="status" className="rounded-md border border-line-strong px-3 py-3 text-[13px] text-fg-muted">
              {activeSensor.message ?? "Sin noches registradas para este sensor en el rango elegido."}
            </p>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <section aria-label="Caudal mínimo nocturno medido" className="rounded-lg bg-surface-base px-4 py-3">
                  <h4 className="mb-2 text-[13px] font-bold">Caudal mínimo nocturno medido ({unit})</h4>
                  <Series
                    values={nights.map((n) => n.min_flow)}
                    reference={
                      activeSensor.baseline
                        ? { value: activeSensor.baseline.median, label: `Mediana ${fmtNum(activeSensor.baseline.median, 2)}` }
                        : undefined
                    }
                    height={160}
                    axes={{ labelsX, unit, decimals: 2 }}
                    tag={`Caudal mínimo nocturno medido del sensor ${activeSensor.node_id}`}
                  />
                </section>

                <section aria-label="Evolución CUSUM nocturno" className="rounded-lg bg-surface-base px-4 py-3">
                  <h4 className="mb-2 text-[13px] font-bold">Suma acumulada (CUSUM) vs límite h</h4>
                  <Series
                    values={nights.map((n) => n.cusum)}
                    band={cusumH != null ? { min: null, max: cusumH } : undefined}
                    outOfBand={{ low: "warning", high: "warning" }}
                    reference={cusumH != null ? { value: cusumH, label: `Límite h = ${fmtNum(cusumH, 2)}` } : undefined}
                    height={160}
                    axes={{ labelsX, unit: "", decimals: 2 }}
                    tag={`Suma acumulada CUSUM del sensor ${activeSensor.node_id}`}
                  />
                </section>
              </div>

              <div
                tabIndex={0}
                role="region"
                aria-label="Detalle por noche"
                className="max-h-60 overflow-auto rounded-md border border-line focus:outline-none focus-visible:ring-2 focus-visible:ring-fg"
              >
                <table className="w-full min-w-[560px] border-collapse text-[13px]">
                  <thead className="sticky top-0 bg-surface-card text-left text-fg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-semibold">Noche</th>
                      <th scope="col" className="px-3 py-2 text-right font-semibold">Mínimo ({unit})</th>
                      <th scope="col" className="px-3 py-2 text-right font-semibold">Horas medidas</th>
                      <th scope="col" className="px-3 py-2 text-right font-semibold">CUSUM</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Observación</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...nights].reverse().map((n) => {
                      const overLimit = n.cusum != null && cusumH != null && n.cusum > cusumH;
                      return (
                        <tr key={n.night} className="border-t border-line bg-surface-base">
                          <td className="px-3 py-1.5 tabular-nums">{shortDay(n.night)}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">
                            {n.min_flow == null ? NO_DATA : fmtNum(n.min_flow, 2)}
                          </td>
                          <td className="px-3 py-1.5 text-right tabular-nums text-fg-muted">
                            {n.measured_hours}/{n.required_hours}
                          </td>
                          <td className={`px-3 py-1.5 text-right tabular-nums ${overLimit ? "font-bold text-status-warning" : ""}`}>
                            {overLimit && <span aria-hidden>▲ </span>}
                            {n.cusum == null ? NO_DATA : fmtNum(n.cusum, 2)}
                          </td>
                          <td className="px-3 py-1.5 text-xs text-fg-muted">
                            {n.reason ?? (overLimit ? "Sobre el límite (posible fuga)" : "—")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
