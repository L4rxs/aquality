// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import type { ProgresoTarea } from "@/components/estado/BarraProgreso";
import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import ShutdownSelector from "./ShutdownSelector";
import ShutdownResults from "./ShutdownResults";
import type { ResultadoCierre, TuberiaCierre } from "@/hooks/useShutdownAnalysis";
import type { FaseCierre } from "@/hooks/useShutdownAnalysis";
import { FileText } from "lucide-react";
import { toast } from "sonner";
import { fmtFechaHoraCompleta, selloColombia } from "@/lib/format";
import { OcupadoEnLinea } from "@/components/estado/Ocupado";

type ShutdownPanelProps = {
  /** Red sobre la que se analiza (la de la barra superior); null mientras carga */
  redNombre: string | null;
  selectedPipeId: string | null;
  onPipeChange: (pipeId: string) => void;
  fase: FaseCierre;
  progreso?: ProgresoTarea;
  error: string | null;
  /** Reintentar tras un error del análisis (paso 0 de F10a). */
  onReintentar?: () => void;
  resultado: ResultadoCierre | null;
  tuberias: TuberiaCierre[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tuberiasGeoJSON: any;
  isLoading: boolean;
  loadError: string | null;
};

const escapar = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

export default function ShutdownPanel({
  redNombre,
  selectedPipeId,
  onPipeChange,
  fase,
  progreso,
  error,
  onReintentar,
  resultado,
  tuberias,
  tuberiasGeoJSON,
  isLoading,
  loadError,
}: ShutdownPanelProps) {
  // Confirmación de maniobra por elemento, por tubería analizada
  const [confirmados, setConfirmados] = useState<{ tubo: string | null; ids: Set<string> }>({
    tubo: null,
    ids: new Set(),
  });
  const vigentes = confirmados.tubo === selectedPipeId ? confirmados.ids : new Set<string>();
  const toggle = (id: string) => {
    const ids = new Set(vigentes);
    if (ids.has(id)) ids.delete(id);
    else ids.add(id);
    setConfirmados({ tubo: selectedPipeId, ids });
  };

  // Borrador imprimible: no se registra en ningún sistema de órdenes, por eso
  // no lleva un consecutivo inventado.
  const imprimirOrden = () => {
    if (!selectedPipeId || !resultado) return;
    const ahora = new Date();
    const id = `BORRADOR-${selloColombia(ahora)}-${selectedPipeId}`;
    const ventana = window.open("", "_blank");
    if (!ventana) {
      toast.error("Habilite las ventanas emergentes para imprimir el borrador.");
      return;
    }
    const { aislamiento, resumen } = resultado;
    const elementos = aislamiento.elementos_cerrados
      .map(
        (e) =>
          `<li>${escapar(e.tipo)} <strong>${escapar(e.id)}</strong> (${escapar(e.nodo_inicio)} → ${escapar(e.nodo_fin)}): ${escapar(e.motivo)} — ${
            vigentes.has(e.id) ? "maniobra confirmada" : "pendiente de confirmar"
          }</li>`
      )
      .join("");
    const rotulo = (n: (typeof resultado.nodos)[number]) =>
      n.estado === "sin_servicio"
        ? n.motivo_estado === "presion_nula"
          ? "■ Sin servicio (presión ≤ 0 mca)"
          : "■ Sin servicio (sin fuente)"
        : n.estado === "bajo_minimo"
        ? "▲ Bajo el mínimo"
        : `▲ Ya bajo la mínima antes del cierre; empeora ${n.delta_peor_mca == null ? "" : -n.delta_peor_mca} mca`;
    const nodos = resultado.nodos
      .filter((n) => n.estado === "sin_servicio" || n.estado === "bajo_minimo" || n.estado === "empeora_bajo_minimo")
      .map(
        (n) =>
          `<tr><td>${escapar(n.id)}</td><td>${n.presion_base_min_mca ?? "Sin datos"}</td><td>${
            n.motivo_estado === "sin_fuente" ? "Sin fuente" : n.presion_cierre_min_mca ?? "Sin datos"
          }</td><td>${escapar(rotulo(n))}</td></tr>`
      )
      .join("");
    ventana.document.write(`<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>${escapar(id)} · Aquality</title>
<style>body{font-family:Arial,sans-serif;margin:32px;font-size:12px}h1{font-size:16px}h2{font-size:13px;border-bottom:1px solid;margin-top:20px}
table{border-collapse:collapse;width:100%}td,th{border:1px solid;padding:4px;text-align:left}.firmas{display:flex;justify-content:space-between;margin-top:48px}
.firmas div{border-top:1px solid;width:200px;text-align:center;padding-top:6px}</style></head><body>
<h1>Borrador de orden de trabajo ${escapar(id)}</h1>
<p>Red: ${escapar(resultado.red.nombre)} · Tubería: <strong>${escapar(selectedPipeId)}</strong> · ${escapar(fmtFechaHoraCompleta(ahora))} (hora de Colombia)</p>
<h2>Qué se cierra</h2><p>${escapar(aislamiento.mensaje)}</p><ul>${elementos}</ul>
<h2>Impacto simulado (${escapar(resultado.simulacion.motor)}, ${resumen.total_nodos} de ${resumen.nodos_en_modelo} nodos)</h2>
<p>Sin servicio: ${resumen.por_estado.sin_servicio} nodos · Bajo el mínimo: ${
      resultado.presion_minima_mca == null ? "Sin datos (sin regla de presión)" : `${resumen.por_estado.bajo_minimo} nodos (< ${resultado.presion_minima_mca} mca)`
    } · Ya bajo el mínimo y empeoran: ${resumen.por_estado.empeora_bajo_minimo} nodos · Demanda sin servicio: ${resumen.demanda_sin_servicio_ls ?? "Sin datos"} L/s · Usuarios afectados: Sin datos</p>
<table><thead><tr><th>Nodo</th><th>Base (mca)</th><th>Cierre (mca)</th><th>Estado</th></tr></thead>
<tbody>${nodos || '<tr><td colspan="4">Ningún nodo queda sin servicio, bajo el mínimo ni empeora bajo él.</td></tr>'}</tbody></table>
<div class="firmas"><div>Director de operación</div><div>Coordinador de cuadrilla</div></div>
<script>window.onload=function(){window.print()}</script></body></html>`);
    ventana.document.close();
  };

  return (
    <ModulePanel title="Analizar un cierre" initialPosition={{ x: 60, y: 70 }} width={420} height={600}>
      <div className="flex flex-col h-full gap-3 overflow-hidden">
        <p className="text-xs text-fg-muted" data-testid="cierre-red">
          Red: <span className="font-bold text-fg">{redNombre ?? "Sin red seleccionada"}</span>
        </p>
        <ShutdownSelector
          selectedPipeId={selectedPipeId}
          onPipeChange={onPipeChange}
          tuberias={tuberias}
          tuberiasGeoJSON={tuberiasGeoJSON}
        />

        {loadError ? (
          <div role="alert" className="rounded-lg border border-status-alarm/40 bg-status-alarm/10 p-3 text-xs text-fg">
            <span className="font-bold text-status-alarm">■ No se pudieron cargar las tuberías.</span> {loadError}
          </div>
        ) : isLoading ? (
          <div className="flex-1 flex flex-col items-center justify-center text-fg-muted">
            <OcupadoEnLinea className="mb-3 w-10 text-fg-muted" />
            <span className="text-xs">Cargando las tuberías de la red…</span>
          </div>
        ) : (
          <ShutdownResults
            selectedPipeId={selectedPipeId}
            fase={fase}
            progreso={progreso}
            error={error}
            onReintentar={onReintentar}
            resultado={resultado}
            confirmados={vigentes}
            onToggleConfirmado={toggle}
          />
        )}

        {resultado && (
          <button
            type="button"
            onClick={imprimirOrden}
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
