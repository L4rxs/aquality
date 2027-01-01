// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import ProgressBar, { type TaskProgress } from "@/components/status/ProgressBar";
import React, { useMemo } from "react";
import { Check, Layers } from "lucide-react";
import type { ClosedElement, ShutdownNodeStatus, ShutdownPhase, ShutdownNode, ShutdownResult } from "@/hooks/useShutdownAnalysis";
import { fmtInt, fmtNum } from "@/lib/format";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import { BusyInline } from "@/components/status/Busy";

type ShutdownResultsProps = {
  selectedPipeId: string | null;
  phase: ShutdownPhase;
  progress?: TaskProgress;
  error: string | null;
  result: ShutdownResult | null;
  confirmed: Set<string>;
  onToggleConfirmed: (id: string) => void;
  /** Retry after an error (step 0 of F10a). */
  onRetry?: () => void;
};

// Order and label of the nodes that change with the shutdown (the rest are not listed)
const LISTED: ShutdownNodeStatus[] = ["sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida"];
const LABEL: Record<ShutdownNodeStatus, string> = {
  sin_servicio: "Sin servicio",
  bajo_minimo: "Bajo el mínimo",
  empeora_bajo_minimo: "Ya bajo el mínimo, empeora",
  con_caida: "Con caída",
  ya_bajo_minimo: "Ya bajo el mínimo",
  sin_cambio: "Sin cambio",
  fuente: "Fuente",
};
const ELEMENT_TYPE: Record<ClosedElement["type"], string> = {
  tuberia: "Tubería",
  valvula: "Válvula",
  bomba: "Bomba",
};

/** Why a node has no service, in words. */
export function withoutServiceReason(n: ShutdownNode): string {
  if (n.status_reason === "presion_nula") return "Presión ≤ 0 mca con el cierre";
  if (n.status_reason === "suministro_agotado") {
    return n.supply_loss_hour_h == null
      ? "Sin suministro durante el cierre"
      : `Sin suministro desde la hora ${fmtNum(n.supply_loss_hour_h, 0)} de la simulación`;
  }
  return "Sin camino a ninguna fuente con el cierre";
}

/**
 * ■ alarm (without service) · ▲ warning (below the minimum, or already below it and worsening more
 * than the drop threshold) · the rest neutral (DESIGN.md).
 */
function Status({ node }: { node: ShutdownNode }) {
  const { status } = node;
  if (status === "sin_servicio") {
    return (
      <span
        className="font-bold text-status-alarm"
        title={withoutServiceReason(node)}
      >
        ■ {LABEL[status]}
      </span>
    );
  }
  if (status === "bajo_minimo") {
    return <span className="font-bold text-status-warning">▲ {LABEL[status]}</span>;
  }
  if (status === "empeora_bajo_minimo") {
    return (
      <span className="font-bold text-status-warning" title="Ya bajo la mínima antes del cierre">
        ▲ Empeora {node.worst_delta_mwc == null ? "" : `${fmtNum(-node.worst_delta_mwc, 1)} mca`}
      </span>
    );
  }
  return <span className="text-fg-muted">{LABEL[status]}</span>;
}

/** Explanation of an affected row, in words. */
function detail(n: ShutdownNode): string | null {
  if (n.status === "sin_servicio") return withoutServiceReason(n);
  if (n.status === "empeora_bajo_minimo" && n.worst_delta_mwc != null) {
    return `Ya bajo la mínima antes del cierre; empeora ${fmtNum(-n.worst_delta_mwc, 1)} mca`;
  }
  return null;
}

const fmtMwc = (v: number | null) => (v == null ? "Sin datos" : fmtNum(v, 1));

export default function ShutdownResults({
  selectedPipeId,
  phase,
  progress,
  error,
  result,
  confirmed,
  onToggleConfirmed,
  onRetry,
}: ShutdownResultsProps) {
  const listed = useMemo<ShutdownNode[]>(() => {
    if (!result) return [];
    const weight = (e: ShutdownNodeStatus) => (LISTED.includes(e) ? LISTED.indexOf(e) : LISTED.length);
    // The backend already classifies as affected those that were below the minimum and worsen more
    // than the drop threshold (empeora_bajo_minimo)
    return result.nodes
      .filter((n) => LISTED.includes(n.status))
      .sort((a, b) => weight(a.status) - weight(b.status) || (a.worst_delta_mwc ?? 0) - (b.worst_delta_mwc ?? 0));
  }, [result]);

  if (!selectedPipeId) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted text-center px-4">
        <Layers className="h-8 w-8 text-fg-muted/30 mb-2.5" />
        <span className="text-xs font-semibold">Ninguna tubería seleccionada</span>
        <span className="text-xs text-fg-subtle mt-1">
          Elija una tubería en la lista o haga clic en el mapa para analizar su cierre.
        </span>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <ErrorWithRetry
        title="No se pudo analizar el cierre."
        detail={error}
        onRetry={onRetry}
        track="Si se repite, revise que la API y el worker de simulación interactiva estén activos."
      />
    );
  }

  if (phase === "simulando" && progress) {
    return (
      <div className="py-8">
        <ProgressBar title="Análisis del cierre" progress={progress} />
      </div>
    );
  }

  if (phase !== "listo" || !result) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted" aria-live="polite">
        <BusyInline className="mb-3 w-10 text-fg-muted" />
        <span className="text-xs font-semibold">
          {phase === "encolando" ? "Enviando el análisis al servidor…" : "Simulando la red completa en el servidor (WNTR)…"}
        </span>
      </div>
    );
  }

  const { summary, isolation } = result;
  const minimum = result.minimum_pressure_mwc;
  const drop = result.drop_threshold_mwc;
  const worsen = summary.by_status.empeora_bajo_minimo;

  return (
    <div className="flex-1 flex flex-col gap-3 overflow-y-auto text-xs scrollbar-thin" data-testid="cierre-resultado">
      {/* Coverage: every node of the model, without cuts */}
      <p className="text-fg-muted" data-testid="cierre-cobertura">
        {fmtInt(summary.total_nodes)} de {fmtInt(summary.nodes_in_model)} nodos analizados · {result.simulation.engine},{" "}
        {fmtNum(result.simulation.duration_h, 0)} h · {fmtNum(result.duration_s, 1)} s
        {result.simulation.model_duration_h ? ` · primeras ${fmtNum(result.simulation.duration_h, 0)} h de ${fmtNum(result.simulation.model_duration_h, 0)}` : ""}
        {result.simulation.quality_skipped ? " · solo presiones (sin calidad)" : ""}
        {result.simulation.base_reused ? " · simulación base reutilizada" : ""}
      </p>

      {/* What was really closed */}
      <div
        className={`rounded-lg border p-2.5 ${
          isolation.mode === "solo_tuberia" ? "border-status-warning/40 bg-status-warning/10" : "border-line bg-surface-raised/35"
        }`}
        data-testid="cierre-aislamiento"
      >
        {isolation.mode === "solo_tuberia" && (
          <span className="font-bold text-status-warning">▲ Sin válvulas del modelo que aíslen el tramo. </span>
        )}
        <span className="text-fg">{isolation.message}</span>
      </div>

      {/* Shutdown zone on the map (step 0A of F27) */}
      <p className="text-fg-muted" data-testid="cierre-zona">
        {result.shutdown_zone?.geometry ? (
          summary.by_status.sin_servicio > 0 ? (
            <><span className="font-bold text-status-alarm">■ Zona de cierre</span> (relleno rojo): deja nodos sin servicio. </>
          ) : (
            <><span className="font-bold text-status-warning">▲ Zona de cierre</span> (contorno ámbar discontinuo). </>
          )
        ) : (
          <>Zona de cierre: sin datos (las tuberías del segmento no tienen geometría). </>
        )}
        {result.shutdown_zone?.criterion}
      </p>

      {/* The tank that was left sustains the network for some hours and then empties */}
      {!!summary.without_service_supply_depleted && summary.first_supply_loss_hour_h != null && (
        <p className="rounded-lg border border-status-alarm/40 bg-status-alarm/10 p-2.5 text-fg" data-testid="cierre-agotamiento">
          <span className="font-bold text-status-alarm">
            ■ Sin suministro desde la hora {fmtNum(summary.first_supply_loss_hour_h, 0)} de la simulación.{" "}
          </span>
          {summary.emptied_tanks?.length
            ? `Se vacía ${summary.emptied_tanks.map((t) => t.id).join(", ")}: `
            : "Se pierde el camino a toda fuente: "}
          {fmtInt(summary.without_service_supply_depleted)} nodos tienen agua hasta entonces y después no. La hora cuenta
          desde el inicio del día simulado.
        </p>
      )}

      {/* Metrics */}
      <div className="grid grid-cols-3 gap-2">
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Sin servicio</span>
          <span className={`text-lg tabular-nums font-bold ${summary.by_status.sin_servicio ? "text-status-alarm" : "text-fg"}`}>
            {summary.by_status.sin_servicio ? "■ " : ""}
            {fmtInt(summary.by_status.sin_servicio)}
          </span>
          <span className="text-fg-muted">sin fuente o ≤ 0 mca</span>
        </div>
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Bajo el mínimo</span>
          <span className={`text-lg tabular-nums font-bold ${summary.by_status.bajo_minimo ? "text-status-warning" : "text-fg"}`}>
            {minimum == null ? "Sin datos" : `${summary.by_status.bajo_minimo ? "▲ " : ""}${fmtInt(summary.by_status.bajo_minimo)}`}
          </span>
          <span
            className="text-fg-muted"
            title={`${result.minimum_pressure_rule.rule ?? ""} ${result.minimum_pressure_rule.note}`.trim()}
          >
            {minimum == null ? "sin regla de presión" : `< ${fmtNum(minimum, 0)} mca (reglas de auditoría)`}
          </span>
        </div>
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Peor caída</span>
          <span className="text-lg tabular-nums font-bold text-fg">
            {summary.maximum_drop_mwc == null ? "Sin datos" : fmtNum(summary.maximum_drop_mwc, 1)}
          </span>
          <span className="text-fg-muted">mca · {fmtInt(summary.nodes_with_drop)} nodos con caída</span>
        </div>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-fg-muted">
        <dt>Demanda sin servicio</dt>
        <dd className="text-fg tabular-nums">
          {summary.demand_without_service_ls == null ? "Sin datos" : `${fmtNum(summary.demand_without_service_ls, 2)} L/s (demanda base del modelo)`}
        </dd>
        <dt>Usuarios afectados</dt>
        <dd className="text-fg" title={result.users_note}>
          {result.affected_users == null ? "Sin datos" : fmtInt(result.affected_users)}
        </dd>
        <dt>Ya bajo el mínimo y empeoran</dt>
        <dd className="text-fg tabular-nums" data-testid="cierre-empeoran">
          {minimum == null ? (
            "Sin datos (sin regla de presión)"
          ) : (
            <>
              {worsen > 0 && <span className="font-bold text-status-warning">▲ </span>}
              {fmtInt(worsen)} nodos empeoran{" "}
              {drop == null
                ? "(sin valor de CAIDA_CRITICA_OPERACION en las reglas de auditoría: se cuenta cualquier caída)"
                : `más de ${fmtNum(drop, 1)} mca (${result.drop_rule.rule ?? "reglas de auditoría"}${
                    result.drop_rule.status === "pendiente_revision_ingeniero" ? ", pendiente de revisión" : ""
                  })`}
            </>
          )}
        </dd>
        <dt>Ya bajo el mínimo</dt>
        <dd className="text-fg tabular-nums">
          {fmtInt(summary.by_status.ya_bajo_minimo)} nodos antes del cierre que no empeoran más que el umbral
        </dd>
      </dl>

      {/* Elements that are closed: confirmable operation plan */}
      <div data-testid="cierre-elementos">
        <span className="block text-fg-muted font-bold mb-1.5">
          Elementos que se cierran ({isolation.closed_elements.length})
        </span>
        <div className="flex flex-col gap-1.5">
          {isolation.closed_elements.map((e) => {
            const ok = confirmed.has(e.id);
            return (
              <button
                key={e.id}
                type="button"
                role="checkbox"
                aria-checked={ok}
                onClick={() => onToggleConfirmed(e.id)}
                className={`min-h-11 flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border text-left transition-colors cursor-pointer ${
                  ok ? "bg-fg/10 border-line-strong" : "bg-surface-base/40 border-line hover:border-line-strong"
                }`}
              >
                <span className="flex flex-col truncate">
                  <span className="tabular-nums font-bold text-fg truncate">
                    {ELEMENT_TYPE[e.type]} {e.id}
                  </span>
                  <span className="text-fg-muted truncate">
                    {e.start_node} → {e.end_node} · {e.reason}
                  </span>
                </span>
                <span
                  aria-hidden
                  className={`h-5 w-5 shrink-0 rounded flex items-center justify-center border ${
                    ok ? "bg-fg border-fg text-surface-base" : "border-line-strong text-transparent"
                  }`}
                >
                  <Check className="h-3.5 w-3.5 stroke-[3px]" />
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Nodes that change with the shutdown */}
      <div className="flex shrink-0 flex-col min-h-[120px]" data-testid="affected-nodes">
        <span className="block text-fg-muted font-bold mb-1.5">Nodos afectados ({fmtInt(listed.length)})</span>
        {listed.length === 0 ? (
          <div className="rounded-lg border border-line bg-surface-base/20 p-3 text-fg">
            Ningún nodo pierde servicio ni presión con este cierre (tolerancia 0,1 mca).
          </div>
        ) : (
          // Scrollable region reachable with the keyboard (axe: scrollable-region-focusable)
          <div
            className="border border-line bg-surface-base/20 rounded-lg overflow-y-auto max-h-56 scrollbar-thin focus-visible:outline-2 focus-visible:outline-steel"
            tabIndex={0}
            role="region"
            aria-label="Nodos afectados por el cierre"
          >
            <table className="w-full text-xs text-fg border-collapse">
              <thead className="sticky top-0 bg-surface-card text-fg-muted font-bold border-b border-line z-10">
                <tr>
                  <th className="px-2 py-1.5 text-left">Nodo</th>
                  <th className="px-1.5 py-1.5 text-right">Base</th>
                  <th className="px-1.5 py-1.5 text-right">Cierre</th>
                  <th className="px-1.5 py-1.5 text-right">Δ</th>
                  <th className="px-1.5 py-1.5 text-right">Estado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line tabular-nums">
                {listed.map((n) => (
                  <tr key={n.id} title={detail(n) ?? undefined}>
                    <td className="px-2 py-1.5 font-bold text-left break-all">
                      {n.id}
                      {detail(n) && <span className="block font-normal text-fg-muted">{detail(n)}</span>}
                    </td>
                    <td className="px-1.5 py-1.5 text-right text-fg-muted">{fmtMwc(n.min_base_pressure_mwc)}</td>
                    <td className="px-1.5 py-1.5 text-right">
                      {n.status_reason === "sin_fuente" ? "—" : fmtMwc(n.min_shutdown_pressure_mwc)}
                    </td>
                    <td className="px-1.5 py-1.5 text-right">{n.worst_delta_mwc == null ? "—" : fmtNum(n.worst_delta_mwc, 1)}</td>
                    <td className="px-1.5 py-1.5 text-right whitespace-nowrap">
                      <Status node={n} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <span className="mt-1 text-fg-subtle">
          Presión mínima (mca) de las {fmtNum(result.simulation.duration_h, 0)} h simuladas; Δ: peor diferencia
          con el cierre.
        </span>
      </div>
    </div>
  );
}
