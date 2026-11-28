// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect, useRef } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import ModificationForm from "./ModificationForm";
import { useSimulacion, useEscenarioStatus, Modificacion } from "@/hooks/useSimulacion";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useRedes } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { Play, Sparkles, CheckCircle, HelpCircle, Loader2, XCircle } from "lucide-react";
import { fmtDateTime } from "@/lib/format";

// Componente principal para construir y simular escenarios What-If — Fase 6 (R13, R23)
export default function ScenarioBuilder() {
  const [nombre, setNombre] = useState("");
  const [modificaciones, setModificaciones] = useState<Modificacion[]>([]);
  const prevEstadoRef = useRef<string | null>(null);

  // Red activa real (mismo criterio que la TopBar: sin selección → red 1)
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const { data: redes } = useRedes();
  const red = redes?.find((r) => r.id === (selectedNetworkId ?? 1)) ?? null;

  // Hooks de simulación y Store global
  const { crearEscenario, isCreando, simularEscenario, isSimulando } = useSimulacion();
  const { activeScenarioId, setActiveScenarioId, setActiveScenarioResults } = useScenarioStore();
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { data: escenario, isLoading: isCargandoStatus } = useEscenarioStatus(activeScenarioId);

  // Nombre por defecto determinista (fecha/hora local), sin aleatorios
  const nombrePorDefecto = () =>
    `Escenario ${fmtDateTime(new Date().toISOString())}`;
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setNombre(nombrePorDefecto());
  }, []);

  // INTEGRACIÓN CRÍTICA: Monitorear transiciones de estado y reportar con toasts de sonner (R16, R23)
  useEffect(() => {
    if (!escenario) return;

    const prevEstado = prevEstadoRef.current;
    const nuevoEstado = escenario.estado;

    if (prevEstado !== nuevoEstado) {
      if (nuevoEstado === "simulando") {
        toast.info("Iniciando simulación hidráulica. Procesando en cola Celery...", {
          id: "sim-toast",
          duration: 6000,
        });
      } else if (nuevoEstado === "completado") {
        const n = escenario.resumen?.total_nodos;
        toast.success(
          n != null ? `Simulación completada: ${n} nodos evaluados.` : "Simulación completada.",
          { id: "sim-toast" }
        );
        
        // Sincronizar resultados del escenario en el Store global para activar DeltaLayer
        if (escenario.resultados) {
          setActiveScenarioResults(escenario.resultados);
        }
      } else if (nuevoEstado === "error") {
        toast.error("La simulación hidráulica falló en el servidor (WNTR).", {
          id: "sim-toast",
          description: escenario.notas_resultado ?? undefined,
        });
      }
      
      prevEstadoRef.current = nuevoEstado;
    }
  }, [escenario, setActiveScenarioResults]);

  // Agregar modificación localmente
  const handleAddMod = (mod: Modificacion) => {
    setModificaciones([...modificaciones, mod]);
    toast.success("Modificación agregada al borrador del escenario.");
  };

  // Quitar modificación localmente
  const handleRemoveMod = (index: number) => {
    setModificaciones(modificaciones.filter((_, i) => i !== index));
    toast.info("Modificación removida.");
  };

  // 1. Crear Escenario en la base de datos (Borrador)
  const handleCreate = async () => {
    if (!nombre.trim()) {
      toast.error("Por favor, especifica un nombre para el escenario.");
      return;
    }

    if (modificaciones.length === 0) {
      toast.error("Debes agregar al menos una modificación virtual al escenario.");
      return;
    }

    if (!red) {
      toast.error("No hay una red seleccionada (o la API de redes no responde).");
      return;
    }

    try {
      const payload = {
        nombre,
        municipio_codigo: red.codigo,
        modificaciones,
      };

      const result = await crearEscenario(payload);
      setActiveScenarioId(result.id);
      prevEstadoRef.current = "borrador";
      
      toast.success(`Escenario "${result.nombre}" creado en estado borrador (ID: ${result.id}). Ready para simulación.`);
    } catch (error) {
      toast.error("Error al registrar el escenario.", { description: describeApiError(error) });
    }
  };

  // 2. Ejecutar Simulación virtual (Regla R16: Confirmación obligatoria)
  const handleSimulate = async () => {
    if (!activeScenarioId) return;

    // Regla R16: Confirmar acción crítica de simulación virtual
    const confirmed = window.confirm(
      `¿Confirmar acción de simulación virtual?\n\nSe lanzará el motor hidráulico (WNTR) para evaluar el impacto de las ${modificaciones.length} modificaciones sobre ${red ? `los ${red.total_nodos} nodos de ${red.nombre}` : "la red"}.`
    );

    if (!confirmed) {
      return;
    }

    try {
      await simularEscenario(activeScenarioId);
    } catch (error) {
      toast.error("Error al encolar la simulación hidráulica.", { description: describeApiError(error) });
    }
  };

  // Limpiar y resetear el cockpit para un escenario nuevo
  const handleReset = () => {
    setActiveScenarioId(null);
    setActiveScenarioResults(null);
    setModificaciones([]);
    setNombre(nombrePorDefecto());
    prevEstadoRef.current = null;
    toast.info("Escenario reiniciado. Listo para uno nuevo.");
  };

  return (
    <ModulePanel
      title="Escenarios"
      width={360}
      height={580}
      initialPosition={{ x: 20, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Cabecera del Panel */}
        <div className="flex flex-col gap-1 border-b border-fg/5 pb-2.5 select-none">
          <span className="text-xs font-bold text-fg-muted block">
            Planificador Hidráulico
          </span>
          <h2 className="text-xs font-bold text-fg tracking-tight flex items-center gap-1.5 mt-0.5">
            <Sparkles className="h-4 w-4 text-status-info" />
            Diseño de Hipótesis de Red
          </h2>
        </div>

        {/* Formulario e Inputs */}
        <div className="flex-1 overflow-y-auto pr-1 no-scrollbar flex flex-col gap-4">
          {/* Campo: Nombre del escenario */}
          <div className="flex flex-col gap-1.5 select-none">
            <label className="text-xs font-bold text-fg-muted">Nombre del Escenario</label>
            <Input
              placeholder="Ej: Cierre de Válvula Sector 1"
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              disabled={!!activeScenarioId}
              className="bg-surface-base/40 border-fg/10 text-xs text-fg h-9 focus-visible:ring-status-info disabled:opacity-75 disabled:cursor-not-allowed"
            />
          </div>

          {/* Estado de Borrador / Modificación */}
          {!activeScenarioId ? (
            <ModificationForm
              modificaciones={modificaciones}
              onAddModificacion={handleAddMod}
              onRemoveModificacion={handleRemoveMod}
            />
          ) : (
            /* Bloque de Escenario Registrado y Stepper de Progreso (R13) */
            <div className="flex flex-col gap-4 p-3 bg-surface-base/40 border border-fg/5 rounded-lg">
              <span className="text-xs font-bold text-steel block select-none">
                Escenario ID: #{activeScenarioId} (Registrado)
              </span>

              {/* Stepper Visual de Progreso */}
              <div className="flex flex-col gap-3 select-none">
                {/* Paso 1: Registro */}
                <div className="flex items-center gap-2.5 text-xs">
                  <CheckCircle className="h-4.5 w-4.5 text-fg shrink-0" />
                  <span className="text-fg-muted">1. Registro en Base de Datos</span>
                </div>

                {/* Paso 2: Simulación Celery */}
                <div className="flex items-center gap-2.5 text-xs">
                  {escenario?.estado === "simulando" ? (
                    <Loader2 className="h-4.5 w-4.5 text-status-warning animate-spin shrink-0" />
                  ) : escenario?.estado === "completado" ? (
                    <CheckCircle className="h-4.5 w-4.5 text-fg shrink-0" />
                  ) : escenario?.estado === "error" ? (
                    <XCircle className="h-4.5 w-4.5 text-status-alarm shrink-0" />
                  ) : (
                    <HelpCircle className="h-4.5 w-4.5 text-fg-muted shrink-0" />
                  )}
                  <span className={`
                    ${escenario?.estado === "simulando" ? "text-status-warning font-semibold" : ""}
                    ${escenario?.estado === "completado" ? "text-fg" : ""}
                    ${escenario?.estado === "error" ? "text-status-alarm" : ""}
                    ${escenario?.estado === "borrador" ? "text-fg-muted" : ""}
                  `} data-testid="scenario-status">
                    2. Cálculo Hidráulico (Celery){escenario?.estado === "completado" ? " - completado" : escenario?.estado === "simulando" ? " - simulando" : escenario?.estado === "error" ? " - error" : ""}
                  </span>
                </div>
              </div>

              {/* Notas del Servidor de Resultados */}
              {escenario?.notas_resultado && (
                <div className="p-2.5 rounded bg-fg/5 border border-line-strong text-xs text-fg tabular-nums leading-relaxed mt-1.5">
                  {escenario.notas_resultado}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Acciones del Footer */}
        <div className="border-t border-fg/5 pt-3.5 flex flex-col gap-2.5 select-none">
          {/* Botón: Crear Escenario */}
          {!activeScenarioId && (
            <Button
              onClick={handleCreate}
              disabled={isCreando || modificaciones.length === 0}
              data-testid="create-scenario-btn"
              className="w-full bg-status-info hover:bg-status-info/90 text-xs font-semibold py-2 cursor-pointer"
            >
              {isCreando ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" />
                  Registrando Escenario...
                </>
              ) : (
                "Crear Escenario (Borrador)"
              )}
            </Button>
          )}

          {/* Botón: Lanzar Simulación Celery */}
          {activeScenarioId && escenario?.estado === "borrador" && (
            <Button
              onClick={handleSimulate}
              disabled={isSimulando}
              data-testid="simulate-btn"
              className="w-full bg-status-warning hover:bg-status-warning/90 text-xs font-semibold py-2 text-surface-base cursor-pointer"
            >
              {isSimulando ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" />
                  Lanzando en cola...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-surface-base mr-1.5" />
                  Simular Escenario
                </>
              )}
            </Button>
          )}

          {/* Botón: Crear otro Escenario (Reset) */}
          {activeScenarioId && escenario?.estado !== "simulando" && (
            <Button
              onClick={handleReset}
              className="w-full bg-surface-raised hover:bg-fg/5 border border-fg/10 hover:border-fg/20 text-fg text-xs font-semibold py-2 cursor-pointer"
            >
              Nuevo escenario
            </Button>
          )}
        </div>
      </div>
    </ModulePanel>
  );
}
