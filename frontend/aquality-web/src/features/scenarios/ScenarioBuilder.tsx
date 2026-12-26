// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect, useRef } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import ModificationForm from "./ModificationForm";
import { useSimulation, useScenarioStatus, Modification } from "@/hooks/useSimulation";
import { useScenarioStore } from "@/store/scenarioStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworks } from "@/hooks/useNetworks";
import { describeApiError } from "@/lib/api/errors";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { Play, Sparkles, CheckCircle, HelpCircle, XCircle } from "lucide-react";
import { fmtDateTime } from "@/lib/format";
import { BusyInline } from "@/components/status/Busy";

// Componente principal para construir y simular escenarios What-If — Fase 6 (R13, R23)
export default function ScenarioBuilder() {
  const [name, setName] = useState("");
  const [changes, setModifications] = useState<Modification[]>([]);
  const previousStatusRef = useRef<string | null>(null);

  // Red activa real
  const activeNetworkId = useActiveNetworkId();
  const { data: networks } = useNetworks();
  const network = networks?.find((r) => r.id === activeNetworkId) ?? null;

  // Hooks de simulación y Store global
  const { createScenario, isCreating, simulateScenario, isSimulating } = useSimulation();
  const { activeScenarioId, setActiveScenarioId, setActiveScenarioResults } = useScenarioStore();
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { data: scenario, isLoading: isLoadingStatus } = useScenarioStatus(activeScenarioId);

  // Nombre por defecto determinista (fecha/hora local), sin aleatorios
  const defaultName = () =>
    `Escenario ${fmtDateTime(new Date().toISOString())}`;
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setName(defaultName());
  }, []);

  // INTEGRACIÓN CRÍTICA: Monitorear transiciones de estado y reportar con toasts de sonner (R16, R23)
  useEffect(() => {
    if (!scenario) return;

    const previousStatus = previousStatusRef.current;
    const newStatus = scenario.status;

    if (previousStatus !== newStatus) {
      if (newStatus === "simulando") {
        toast.info("Iniciando simulación hidráulica. Procesando en cola Celery...", {
          id: "sim-toast",
          duration: 6000,
        });
      } else if (newStatus === "completado") {
        const n = scenario.summary?.total_nodes;
        toast.success(
          n != null ? `Simulación completada: ${n} nodos evaluados.` : "Simulación completada.",
          { id: "sim-toast" }
        );
        
        // Sincronizar resultados del escenario en el Store global para activar DeltaLayer
        if (scenario.results) {
          setActiveScenarioResults(scenario.results);
        }
      } else if (newStatus === "error") {
        toast.error("La simulación hidráulica falló en el servidor (WNTR).", {
          id: "sim-toast",
          description: scenario.result_notes ?? undefined,
        });
      }
      
      previousStatusRef.current = newStatus;
    }
  }, [scenario, setActiveScenarioResults]);

  // Agregar modificación localmente
  const handleAddMod = (mod: Modification) => {
    setModifications([...changes, mod]);
    toast.success("Modificación agregada al borrador del escenario.");
  };

  // Quitar modificación localmente
  const handleRemoveMod = (index: number) => {
    setModifications(changes.filter((_, i) => i !== index));
    toast.info("Modificación removida.");
  };

  // 1. Crear Escenario en la base de datos (Borrador)
  const handleCreate = async () => {
    if (!name.trim()) {
      toast.error("Por favor, especifica un nombre para el escenario.");
      return;
    }

    if (changes.length === 0) {
      toast.error("Debes agregar al menos una modificación virtual al escenario.");
      return;
    }

    if (!network) {
      toast.error("No hay una red seleccionada (o la API de redes no responde).");
      return;
    }

    try {
      const payload = {
        name,
        network_code: network.code,
        changes,
      };

      const result = await createScenario(payload);
      setActiveScenarioId(result.id);
      previousStatusRef.current = "borrador";
      
      toast.success(`Escenario "${result.name}" creado en estado borrador (ID: ${result.id}). Ready para simulación.`);
    } catch (error) {
      toast.error("Error al registrar el escenario.", { description: describeApiError(error) });
    }
  };

  // 2. Ejecutar Simulación virtual (Regla R16: Confirmación obligatoria)
  const handleSimulate = async () => {
    if (!activeScenarioId) return;

    // Regla R16: Confirmar acción crítica de simulación virtual
    const confirmed = window.confirm(
      `¿Confirmar acción de simulación virtual?\n\nSe lanzará el motor hidráulico (WNTR) para evaluar el impacto de las ${changes.length} modificaciones sobre ${network ? `los ${network.total_nodes} nodos de ${network.name}` : "la red"}.`
    );

    if (!confirmed) {
      return;
    }

    try {
      await simulateScenario(activeScenarioId);
    } catch (error) {
      toast.error("Error al encolar la simulación hidráulica.", { description: describeApiError(error) });
    }
  };

  // Limpiar y resetear el cockpit para un escenario nuevo
  const handleReset = () => {
    setActiveScenarioId(null);
    setActiveScenarioResults(null);
    setModifications([]);
    setName(defaultName());
    previousStatusRef.current = null;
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
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={!!activeScenarioId}
              className="bg-surface-base/40 border-fg/10 text-xs text-fg h-9 focus-visible:ring-status-info disabled:opacity-75 disabled:cursor-not-allowed"
            />
          </div>

          {/* Estado de Borrador / Modificación */}
          {!activeScenarioId ? (
            <ModificationForm
              changes={changes}
              onAddChange={handleAddMod}
              onRemoveChange={handleRemoveMod}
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
                  {scenario?.status === "simulando" ? (
                    <BusyInline className="text-status-warning shrink-0" />
                  ) : scenario?.status === "completado" ? (
                    <CheckCircle className="h-4.5 w-4.5 text-fg shrink-0" />
                  ) : scenario?.status === "error" ? (
                    <XCircle className="h-4.5 w-4.5 text-status-alarm shrink-0" />
                  ) : (
                    <HelpCircle className="h-4.5 w-4.5 text-fg-muted shrink-0" />
                  )}
                  <span className={`
                    ${scenario?.status === "simulando" ? "text-status-warning font-semibold" : ""}
                    ${scenario?.status === "completado" ? "text-fg" : ""}
                    ${scenario?.status === "error" ? "text-status-alarm" : ""}
                    ${scenario?.status === "borrador" ? "text-fg-muted" : ""}
                  `} data-testid="scenario-status">
                    2. Cálculo Hidráulico (Celery){scenario?.status === "completado" ? " - completado" : scenario?.status === "simulando" ? " - simulando" : scenario?.status === "error" ? " - error" : ""}
                  </span>
                </div>
              </div>

              {/* Notas del Servidor de Resultados */}
              {scenario?.result_notes && (
                <div className="p-2.5 rounded bg-fg/5 border border-line-strong text-xs text-fg tabular-nums leading-relaxed mt-1.5">
                  {scenario.result_notes}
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
              disabled={isCreating || changes.length === 0}
              data-testid="create-scenario-btn"
              className="w-full bg-status-info hover:bg-status-info/90 text-xs font-semibold py-2 cursor-pointer"
            >
              {isCreating ? (
                <>
                  <BusyInline className="mr-1.5" />
                  Registrando Escenario...
                </>
              ) : (
                "Crear Escenario (Borrador)"
              )}
            </Button>
          )}

          {/* Botón: Lanzar Simulación Celery */}
          {activeScenarioId && scenario?.status === "borrador" && (
            <Button
              onClick={handleSimulate}
              disabled={isSimulating}
              data-testid="simulate-btn"
              className="w-full bg-status-warning hover:bg-status-warning/90 text-xs font-semibold py-2 text-surface-base cursor-pointer"
            >
              {isSimulating ? (
                <>
                  <BusyInline className="mr-1.5" />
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
          {activeScenarioId && scenario?.status !== "simulando" && (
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
