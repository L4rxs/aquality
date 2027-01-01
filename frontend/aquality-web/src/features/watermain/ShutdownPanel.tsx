// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import DemoBadge from "@/components/DemoBadge";
import type { TaskProgress } from "@/components/status/ProgressBar";
import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import ShutdownSelector from "./ShutdownSelector";
import ShutdownResults from "./ShutdownResults";
import type { ShutdownResult, ShutdownPipe, PipeCollection } from "@/hooks/useShutdownAnalysis";
import type { ShutdownPhase } from "@/hooks/useShutdownAnalysis";
import { FileText } from "lucide-react";
import { toast } from "sonner";
import { fmtFullDateTime, colombiaStamp } from "@/lib/format";
import { BusyInline } from "@/components/status/Busy";

type ShutdownPanelProps = {
  /** Network being analysed (that of the top bar); null while loading */
  networkName: string | null;
  /** Demonstration network: the panel and the printed draft say so (E0e). */
  isDemo?: boolean;
  selectedPipeId: string | null;
  onPipeChange: (pipeId: string) => void;
  phase: ShutdownPhase;
  progress?: TaskProgress;
  error: string | null;
  /** Retry after an analysis error (step 0 of F10a). */
  onRetry?: () => void;
  result: ShutdownResult | null;
  pipes: ShutdownPipe[];
  pipesGeoJSON: PipeCollection | null;
  isLoading: boolean;
  loadError: string | null;
};

const escape = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

export default function ShutdownPanel({
  networkName,
  isDemo = false,
  selectedPipeId,
  onPipeChange,
  phase,
  progress,
  error,
  onRetry,
  result,
  pipes,
  pipesGeoJSON,
  isLoading,
  loadError,
}: ShutdownPanelProps) {
  // Operation confirmation per element, per analysed pipe
  const [confirmed, setConfirmed] = useState<{ pipe: string | null; ids: Set<string> }>({
    pipe: null,
    ids: new Set(),
  });
  const current = confirmed.pipe === selectedPipeId ? confirmed.ids : new Set<string>();
  const toggle = (id: string) => {
    const ids = new Set(current);
    if (ids.has(id)) ids.delete(id);
    else ids.add(id);
    setConfirmed({ pipe: selectedPipeId, ids });
  };

  // Printable draft: it is not registered in any work order system, so it carries no invented
  // consecutive number.
  const printOrder = () => {
    if (!selectedPipeId || !result) return;
    const now = new Date();
    const id = `BORRADOR-${colombiaStamp(now)}-${selectedPipeId}`;
    const printWindow = window.open("", "_blank");
    if (!printWindow) {
      toast.error("Habilite las ventanas emergentes para imprimir el borrador.");
      return;
    }
    const { isolation, summary } = result;
    const elements = isolation.closed_elements
      .map(
        (e) =>
          `<li>${escape(e.type)} <strong>${escape(e.id)}</strong> (${escape(e.start_node)} → ${escape(e.end_node)}): ${escape(e.reason)} — ${
            current.has(e.id) ? "maniobra confirmada" : "pendiente de confirmar"
          }</li>`
      )
      .join("");
    const label = (n: (typeof result.nodes)[number]) =>
      n.status === "sin_servicio"
        ? n.status_reason === "presion_nula"
          ? "■ Sin servicio (presión ≤ 0 mca)"
          : n.status_reason === "suministro_agotado" && n.supply_loss_hour_h != null
          ? `■ Sin servicio desde la hora ${n.supply_loss_hour_h} de la simulación`
          : "■ Sin servicio (sin fuente)"
        : n.status === "bajo_minimo"
        ? "▲ Bajo el mínimo"
        : `▲ Ya bajo la mínima antes del cierre; empeora ${n.worst_delta_mwc == null ? "" : -n.worst_delta_mwc} mca`;
    const nodes = result.nodes
      .filter((n) => n.status === "sin_servicio" || n.status === "bajo_minimo" || n.status === "empeora_bajo_minimo")
      .map(
        (n) =>
          `<tr><td>${escape(n.id)}</td><td>${n.min_base_pressure_mwc ?? "Sin datos"}</td><td>${
            n.status_reason === "sin_fuente" ? "Sin fuente" : n.min_shutdown_pressure_mwc ?? "Sin datos"
          }</td><td>${escape(label(n))}</td></tr>`
      )
      .join("");
    printWindow.document.write(`<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>${escape(id)} · Aquality</title>
<style>body{font-family:Arial,sans-serif;margin:32px;font-size:12px}h1{font-size:16px}h2{font-size:13px;border-bottom:1px solid;margin-top:20px}
table{border-collapse:collapse;width:100%}td,th{border:1px solid;padding:4px;text-align:left}.firmas{display:flex;justify-content:space-between;margin-top:48px}
.firmas div{border-top:1px solid;width:200px;text-align:center;padding-top:6px}</style></head><body>
<h1>Borrador de orden de trabajo ${escape(id)}</h1>
${isDemo ? "<p><strong>RED DE DEMOSTRACIÓN: no es el modelo del operador. No use este borrador para operar.</strong></p>" : ""}
<p>Red: ${escape(result.network.name)} · Tubería: <strong>${escape(selectedPipeId)}</strong> · ${escape(fmtFullDateTime(now))} (hora de Colombia)</p>
<h2>Qué se cierra</h2><p>${escape(isolation.message)}</p><ul>${elements}</ul>
<h2>Impacto simulado (${escape(result.simulation.engine)}, ${summary.total_nodes} de ${summary.nodes_in_model} nodos)</h2>
<p>Sin servicio: ${summary.by_status.sin_servicio} nodos · Bajo el mínimo: ${
      result.minimum_pressure_mwc == null ? "Sin datos (sin regla de presión)" : `${summary.by_status.bajo_minimo} nodos (< ${result.minimum_pressure_mwc} mca)`
    } · Ya bajo el mínimo y empeoran: ${summary.by_status.empeora_bajo_minimo} nodos · Demanda sin servicio: ${summary.demand_without_service_ls ?? "Sin datos"} L/s · Usuarios afectados: Sin datos</p>
<table><thead><tr><th>Nodo</th><th>Base (mca)</th><th>Cierre (mca)</th><th>Estado</th></tr></thead>
<tbody>${nodes || '<tr><td colspan="4">Ningún nodo queda sin servicio, bajo el mínimo ni empeora bajo él.</td></tr>'}</tbody></table>
<div class="firmas"><div>Director de operación</div><div>Coordinador de cuadrilla</div></div>
<script>window.onload=function(){window.print()}</script></body></html>`);
    printWindow.document.close();
  };

  return (
    <ModulePanel title="Analizar un cierre" initialPosition={{ x: 60, y: 70 }} width={420} height={600}>
      <div className="flex flex-col h-full gap-3 overflow-hidden">
        <p className="text-xs text-fg-muted" data-testid="cierre-red">
          Red: <span className="font-bold text-fg">{networkName ?? "Sin red seleccionada"}</span>
          {isDemo && <DemoBadge className="ml-2" />}
        </p>
        <ShutdownSelector
          selectedPipeId={selectedPipeId}
          onPipeChange={onPipeChange}
          pipes={pipes}
          pipesGeoJSON={pipesGeoJSON}
        />

        {loadError ? (
          <div role="alert" className="rounded-lg border border-status-alarm/40 bg-status-alarm/10 p-3 text-xs text-fg">
            <span className="font-bold text-status-alarm">■ No se pudieron cargar las tuberías.</span> {loadError}
          </div>
        ) : isLoading ? (
          <div className="flex-1 flex flex-col items-center justify-center text-fg-muted">
            <BusyInline className="mb-3 w-10 text-fg-muted" />
            <span className="text-xs">Cargando las tuberías de la red…</span>
          </div>
        ) : (
          <ShutdownResults
            selectedPipeId={selectedPipeId}
            phase={phase}
            progress={progress}
            error={error}
            onRetry={onRetry}
            result={result}
            confirmed={current}
            onToggleConfirmed={toggle}
          />
        )}

        {result && (
          <button
            type="button"
            onClick={printOrder}
            className="w-full min-h-11 rounded-lg font-bold text-xs text-surface-card bg-fg hover:bg-fg/90 active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            <FileText className="h-3.5 w-3.5" />
            Imprimir borrador de orden de trabajo
          </button>
        )}
      </div>
    </ModulePanel>
  );
}
