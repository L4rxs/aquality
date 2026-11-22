"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import ShutdownSelector, { PipelineInfo } from "./ShutdownSelector";
import ShutdownResults from "./ShutdownResults";
import { useShutdownAnalysis } from "@/hooks/useShutdownAnalysis";
import { FileText } from "lucide-react";
import { toast } from "sonner";

type ShutdownPanelProps = {
  selectedPipeId: string | null;
  onPipeChange: (pipeId: string) => void;
  // Expone el GeoJSON y las válvulas hacia afuera para el mapa overlay
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  onAnalysisUpdate: (data: { valves: any[]; affectedNodes: any[]; GeoJSON: any }) => void;
};

export default function ShutdownPanel({
  selectedPipeId,
  onPipeChange,
  onAnalysisUpdate,
}: ShutdownPanelProps) {
  // Hook local del motor de simulación local WASM (R8, R23)
  const {
    isLoading,
    isSimulating,
    valves,
    affectedNodes,
    metrics,
    tuberias,
    tuberiasGeoJSON,
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    nodosGeoJSON,
    setValves,
  } = useShutdownAnalysis(selectedPipeId);

  // Sincronizar los resultados del análisis con el mapa overlay cada vez que cambien
  React.useEffect(() => {
    onAnalysisUpdate({
      valves,
      affectedNodes,
      GeoJSON: tuberiasGeoJSON,
    });
  }, [valves, affectedNodes, tuberiasGeoJSON, onAnalysisUpdate]);

  // Permitir confirmar síncronamente el cierre de cada válvula en UI
  const handleToggleValve = (valveId: string) => {
    setValves((prev) =>
      prev.map((v) => (v.id === valveId ? { ...v, confirmado: !v.confirmado } : v))
    );
  };

  // Generar Orden de Trabajo oficial en PDF para impresión (R16, R23)
  const handleGenerateWorkOrder = () => {
    if (!selectedPipeId || !metrics) return;

    // Confirmación crítica del operador antes de maniobra física
    const isConfirmed = window.confirm(
      `[BLUE360] ¿Desea generar la Orden de Trabajo Oficial para el tramo de red ${selectedPipeId}?\n\nSe compilará un plan de maniobras detallado para el cierre de las válvulas de aislamiento.`
    );
    if (!isConfirmed) return;

    // Identificador determinista (fecha-hora + tramo). Es un BORRADOR imprimible:
    // no se registra en ningún sistema de órdenes, por eso no se inventa un consecutivo.
    const ahora = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    const numOrder = `BORRADOR-${ahora.getFullYear()}${pad(ahora.getMonth() + 1)}${pad(ahora.getDate())}-${pad(ahora.getHours())}${pad(ahora.getMinutes())}-${selectedPipeId}`;
    const dateStr = ahora.toLocaleString();

    const printWindow = window.open("", "_blank");
    if (!printWindow) {
      toast.error("Habilite los popups en su navegador para descargar el plan imprimible.");
      return;
    }

    const valvesHtml = valves
      .map(
        (v) => `
        <li style="margin-bottom: 6px;">
          <strong>Válvula ${v.id}</strong> (En extremo de tramo ${v.pipeId}, conectada a nodo <strong>${v.nodoId}</strong>) - 
          <span style="font-weight: bold; color: ${v.confirmado ? "#A8AFB7" : "#F2B233"};">
            [${v.confirmado ? "✓ MANIOBRA PROGRAMADA" : "⚠ PENDIENTE DE CIERRE"}]
          </span>
        </li>`
      )
      .join("");

    const nodesHtml = affectedNodes
      .filter((n) => n.tipo === "afectado" || n.tipo === "critico")
      .map(
        (n) => `
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 8px; font-family: monospace; font-weight: bold;">${n.id}</td>
          <td style="padding: 8px; text-align: center; color: #4A5159;">${n.presionBase} mca</td>
          <td style="padding: 8px; text-align: center; font-weight: bold;">${n.presionShutdown} mca</td>
          <td style="padding: 8px; text-align: right; font-weight: bold; color: ${n.tipo === "afectado" ? "#FF4D4D" : "#F2B233"};">
            ${n.tipo === "afectado" ? "SUSPENDIDO (SIN AGUA)" : "BAJA PRESIÓN"}
          </td>
        </tr>`
      )
      .join("");

    printWindow.document.write(`
      <html>
        <head>
          <title>Orden de Trabajo ${numOrder} - Blue360</title>
          <style>
            body { font-family: 'Segoe UI', Arial, sans-serif; color: #23272B; margin: 40px; }
            .header { border-bottom: 2px solid #FF4D4D; padding-bottom: 14px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: center; }
            .logo { font-size: 22px; font-weight: bold; color: #FF4D4D; }
            .meta { font-size: 11px; color: #868E97; margin-top: 4px; }
            .title { font-size: 16px; font-weight: bold; color: #1B1E21; }
            .section { margin-bottom: 24px; }
            .section-title { font-size: 13px; font-weight: bold; color: #FF4D4D; border-bottom: 1px solid #e5e7eb; padding-bottom: 6px; margin-bottom: 12px; text-transform: uppercase; }
            .metrics { display: flex; gap: 16px; margin-bottom: 20px; }
            .metric-card { flex: 1; padding: 12px; border: 1px solid #e5e7eb; border-radius: 8px; background: #E8EAEC; text-align: center; }
            .metric-val { font-size: 18px; font-weight: bold; color: #FF4D4D; }
            .metric-lbl { font-size: 9px; color: #868E97; text-transform: uppercase; margin-top: 4px; }
            ul { padding-left: 20px; font-size: 12px; line-height: 1.6; }
            table { width: 100%; border-collapse: collapse; font-size: 11px; margin-top: 10px; }
            th { background: #f3f4f6; padding: 8px; border: 1px solid #e5e7eb; font-weight: bold; text-align: left; }
            .footer { margin-top: 40px; font-size: 10px; color: #A8AFB7; text-align: center; border-top: 1px solid #e5e7eb; padding-top: 10px; }
          </style>
        </head>
        <body>
          <div class="header">
            <div>
              <div class="logo">AQUALITY PLATFORM</div>
              <div class="meta">Gemelo Digital Hidráulico - Cereté, Córdoba</div>
            </div>
            <div style="text-align: right;">
              <div class="title">${numOrder}</div>
              <div class="meta">Fecha de Maniobra: ${dateStr}</div>
            </div>
          </div>

          <div class="section">
            <div class="section-title">Resumen de Maniobra Operativa</div>
            <p style="font-size: 12px; line-height: 1.5; margin: 0;">
              Se ha autorizado la suspensión y aislamiento temporal del tramo de tubería de distribución <strong>${selectedPipeId}</strong> para labores de reparación de fuga / mantenimiento preventivo. 
              El equipo de cuadrilla debe proceder al cierre programado de las válvulas de aislamiento listadas debajo.
            </p>
          </div>

          <div class="section">
            <div class="section-title">Métricas de Impacto (Simuladas con WASM Local)</div>
            <div class="metrics">
              <div class="metric-card">
                <div class="metric-val">${metrics.nodosAfectados}</div>
                <div class="metric-lbl">Clientes Sin Servicio</div>
              </div>
              <div class="metric-card">
                <div class="metric-val">${metrics.nodosCriticos}</div>
                <div class="metric-lbl">Nodos en Presión Crítica</div>
              </div>
              <div class="metric-card">
                <div class="metric-val">${metrics.caidaPresionPromedio} mca</div>
                <div class="metric-lbl">Pérdida de Presión Promedio</div>
              </div>
            </div>
          </div>

          <div class="section">
            <div class="section-title">Plan de Maniobra: Cierre de Válvulas</div>
            <p style="font-size: 11px; color: #4A5159; margin: 0 0 10px 0;">
              Cierre las siguientes válvulas de aislamiento virtual para despresurizar y cortar el flujo en el tramo burst:
            </p>
            <ul style="margin: 0; padding-left: 20px;">
              ${valvesHtml}
            </ul>
          </div>

          <div class="section">
            <div class="section-title">Afectaciones Estimadas de Red (Juntas de Presión)</div>
            <table>
              <thead>
                <tr>
                  <th style="padding: 8px; border: 1px solid #e5e7eb;">ID de Junta</th>
                  <th style="padding: 8px; border: 1px solid #e5e7eb; text-align: center;">Presión Base</th>
                  <th style="padding: 8px; border: 1px solid #e5e7eb; text-align: center;">Presión Cierre</th>
                  <th style="padding: 8px; border: 1px solid #e5e7eb; text-align: right;">Estado de Abastecimiento</th>
                </tr>
              </thead>
              <tbody>
                ${nodesHtml.length > 0 ? nodesHtml : '<tr><td colspan="4" style="text-align:center; padding:12px; color: #A8AFB7; font-weight:bold;">¡Ningún nodo residencial afectado! Red robusta con servicio alternativo.</td></tr>'}
              </tbody>
            </table>
          </div>

          <div style="margin-top: 50px; display: flex; justify-content: space-between; font-size: 11px;">
            <div style="border-top: 1px solid #A8AFB7; width: 180px; text-align: center; padding-top: 8px;">
              Firma Director de Operación
            </div>
            <div style="border-top: 1px solid #A8AFB7; width: 180px; text-align: center; padding-top: 8px;">
              Firma Coordinador de Cuadrilla
            </div>
          </div>

          <div class="footer">
            Orden de Trabajo de Contingencia - Red de Acueducto de Cereté. Generado por Blue360.
          </div>

          <script>
            window.onload = function() {
              window.print();
            }
          </script>
        </body>
      </html>
    `);
    printWindow.document.close();
    toast.success(`Orden de trabajo ${numOrder} generada.`);
  };

  return (
    <ModulePanel
      title="Cierre de tuberías"
      initialPosition={{ x: 60, y: 70 }}
      width={400}
      height={520}
    >
      <div className="flex flex-col h-full gap-4 overflow-hidden">
        {/* Selector de tuberías */}
        <ShutdownSelector
          selectedPipeId={selectedPipeId}
          onPipeChange={onPipeChange}
          tuberias={tuberias}
          tuberiasGeoJSON={tuberiasGeoJSON}
        />

        {/* Resultados y lista virtualizada */}
        {isLoading ? (
          <div className="flex-1 flex flex-col items-center justify-center text-fg-muted">
            <div className="h-6 w-6 animate-spin rounded-full border-2 border-status-alarm border-t-transparent mb-3" />
            <span className="text-xs">Inicializando motor de simulación local (WASM)...</span>
          </div>
        ) : (
          <ShutdownResults
            selectedPipeId={selectedPipeId}
            valves={valves}
            onToggleValve={handleToggleValve}
            affectedNodes={affectedNodes}
            metrics={metrics}
            isSimulating={isSimulating}
          />
        )}

        {/* Acciones del plan */}
        {selectedPipeId && !isLoading && !isSimulating && (
          <button
            type="button"
            onClick={handleGenerateWorkOrder}
            className="w-full py-2.5 rounded-lg font-bold text-xs text-surface-card bg-fg hover:bg-[#E5E7EB] active:scale-[0.98] transition-all flex items-center justify-center gap-2 cursor-pointer"
          >
            <FileText className="h-3.5 w-3.5" />
            Generar Orden de Trabajo (PDF)
          </button>
        )}
      </div>
    </ModulePanel>
  );
}
