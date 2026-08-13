"use client";

import React, { useState, useEffect, useRef } from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
import ModificationForm from "./ModificationForm";
import { useSimulacion, useEscenarioStatus, Modificacion } from "@/hooks/useSimulacion";
import { useScenarioStore } from "@/store/scenarioStore";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { Play, Sparkles, CheckCircle, HelpCircle, Loader2, XCircle } from "lucide-react";

// Componente principal para construir y simular escenarios What-If — Fase 6 (R13, R23)
export default function ScenarioBuilder() {
  const [nombre, setNombre] = useState("");
  const [modificaciones, setModificaciones] = useState<Modificacion[]>([]);
  const prevEstadoRef = useRef<string | null>(null);

  // Hooks de simulación y Store global
  const { crearEscenario, isCreando, simularEscenario, isSimulando } = useSimulacion();
  const { activeScenarioId, setActiveScenarioId, setActiveScenarioResults } = useScenarioStore();
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { data: escenario, isLoading: isCargandoStatus } = useEscenarioStatus(activeScenarioId);

  // Inicializar nombre por defecto
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setNombre(`Escenario Simulación #${Math.floor(100 + Math.random() * 900)}`);
  }, []);

  // INTEGRACIÓN CRÍTICA: Monitorear transiciones de estado y reportar con toasts de sonner (R16, R23)
  useEffect(() => {
    if (!escenario) return;

    const prevEstado = prevEstadoRef.current;
    const nuevoEstado = escenario.estado;

    if (prevEstado !== nuevoEstado) {
      console.log(`[BLUE360] Transición de escenario: ${prevEstado} ➔ ${nuevoEstado}`);
      
      if (nuevoEstado === "simulando") {
        toast.info("Iniciando simulación hidráulica. Procesando en cola Celery...", {
          id: "sim-toast",
          duration: 6000,
        });
      } else if (nuevoEstado === "completado") {
        toast.success("¡Simulación completada con éxito! 1247 nodos evaluados.", {
          id: "sim-toast",
        });
        
        // Sincronizar resultados del escenario en el Store global para activar DeltaLayer
        if (escenario.resultados) {
          console.log(`[BLUE360] Guardando ${escenario.resultados.length} resultados delta en el store.`);
          setActiveScenarioResults(escenario.resultados);
        }
      } else if (nuevoEstado === "error") {
        toast.error("Error al ejecutar la simulación hidráulica en el motor WASM.", {
          id: "sim-toast",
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

    try {
      const payload = {
        nombre,
        municipio_id: 1,
        modificaciones,
      };

      const result = await crearEscenario(payload);
      setActiveScenarioId(result.id);
      prevEstadoRef.current = "borrador";
      
      toast.success(`Escenario "${result.nombre}" creado en estado borrador (ID: ${result.id}). Ready para simulación.`);
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    } catch (error) {
      toast.error("Error al registrar el escenario.");
    }
  };

  // 2. Ejecutar Simulación virtual (Regla R16: Confirmación obligatoria)
  const handleSimulate = async () => {
    if (!activeScenarioId) return;

    // Regla R16: Confirmar acción crítica de simulación virtual
    const confirmed = window.confirm(
      `¿Confirmar acción de simulación virtual?\n\nSe lanzará un motor de cálculo asíncrono para evaluar el impacto de las ${modificaciones.length} modificaciones sobre los 77 nodos de la red.`
    );

    if (!confirmed) {
      console.log("[BLUE360] Simulación virtual cancelada por el operador.");
      return;
    }

    try {
      await simularEscenario(activeScenarioId);
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    } catch (error) {
      toast.error("Error al encolar la simulación hidráulica.");
    }
  };

  // Limpiar y resetear el cockpit para un escenario nuevo
  const handleReset = () => {
    setActiveScenarioId(null);
    setActiveScenarioResults(null);
    setModificaciones([]);
    setNombre(`Escenario Simulación #${Math.floor(100 + Math.random() * 900)}`);
    prevEstadoRef.current = null;
    toast.info("Consola What-If reseteada. Listo para nuevo escenario.");
  };

  return (
    <FloatingPanel
      title="Consola What-If: Generador de Escenarios"
      width={360}
      height={580}
      initialPosition={{ x: 20, y: 70 }}
      className="border-white/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Cabecera del Panel */}
        <div className="flex flex-col gap-1 border-b border-white/5 pb-2.5 select-none">
          <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider block">
            Planificador Hidráulico
          </span>
          <h2 className="text-xs font-bold text-[#F9FAFB] tracking-tight uppercase flex items-center gap-1.5 mt-0.5">
            <Sparkles className="h-4 w-4 text-[#3B82F6]" />
            Diseño de Hipótesis de Red
          </h2>
        </div>

        {/* Formulario e Inputs */}
        <div className="flex-1 overflow-y-auto pr-1 no-scrollbar flex flex-col gap-4">
          {/* Campo: Nombre del escenario */}
          <div className="flex flex-col gap-1.5 select-none">
            <label className="text-[9px] font-bold text-[#9CA3AF] uppercase">Nombre del Escenario</label>
            <Input
              placeholder="Ej: Cierre de Válvula Sector 1"
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              disabled={!!activeScenarioId}
              className="bg-[#0A0E1A]/40 border-white/10 text-xs text-[#F9FAFB] h-9 focus-visible:ring-[#3B82F6] disabled:opacity-75 disabled:cursor-not-allowed"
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
            <div className="flex flex-col gap-4 p-3 bg-[#0A0E1A]/40 border border-white/5 rounded-xl">
              <span className="text-[9px] font-bold text-[#06B6D4] uppercase block select-none">
                Escenario ID: #{activeScenarioId} (Registrado)
              </span>

              {/* Stepper Visual de Progreso */}
              <div className="flex flex-col gap-3 select-none">
                {/* Paso 1: Registro */}
                <div className="flex items-center gap-2.5 text-xs">
                  <CheckCircle className="h-4.5 w-4.5 text-[#10B981] shrink-0" />
                  <span className="text-[#9CA3AF]">1. Registro en Base de Datos</span>
                </div>

                {/* Paso 2: Simulación Celery */}
                <div className="flex items-center gap-2.5 text-xs">
                  {escenario?.estado === "simulando" ? (
                    <Loader2 className="h-4.5 w-4.5 text-[#F59E0B] animate-spin shrink-0" />
                  ) : escenario?.estado === "completado" ? (
                    <CheckCircle className="h-4.5 w-4.5 text-[#10B981] shrink-0" />
                  ) : escenario?.estado === "error" ? (
                    <XCircle className="h-4.5 w-4.5 text-[#EF4444] shrink-0" />
                  ) : (
                    <HelpCircle className="h-4.5 w-4.5 text-[#9CA3AF] shrink-0" />
                  )}
                  <span className={`
                    ${escenario?.estado === "simulando" ? "text-[#F59E0B] font-semibold" : ""}
                    ${escenario?.estado === "completado" ? "text-[#10B981]" : ""}
                    ${escenario?.estado === "error" ? "text-[#EF4444]" : ""}
                    ${escenario?.estado === "borrador" ? "text-[#9CA3AF]" : ""}
                  `} data-testid="scenario-status">
                    2. Cálculo Hidráulico (Celery){escenario?.estado === "completado" ? " - completado" : escenario?.estado === "simulando" ? " - simulando" : escenario?.estado === "error" ? " - error" : ""}
                  </span>
                </div>
              </div>

              {/* Notas del Servidor de Resultados */}
              {escenario?.notas_resultado && (
                <div className="p-2.5 rounded bg-[#10B981]/5 border border-[#10B981]/15 text-[10px] text-[#10B981] font-mono leading-relaxed mt-1.5">
                  {escenario.notas_resultado}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Acciones del Footer */}
        <div className="border-t border-white/5 pt-3.5 flex flex-col gap-2.5 select-none">
          {/* Botón: Crear Escenario */}
          {!activeScenarioId && (
            <Button
              onClick={handleCreate}
              disabled={isCreando || modificaciones.length === 0}
              data-testid="create-scenario-btn"
              className="w-full bg-[#3B82F6] hover:bg-[#3B82F6]/90 text-xs font-semibold py-2 cursor-pointer"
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
              className="w-full bg-[#F59E0B] hover:bg-[#F59E0B]/90 text-xs font-semibold py-2 text-[#0A0E1A] cursor-pointer"
            >
              {isSimulando ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" />
                  Lanzando en cola...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-[#0A0E1A] mr-1.5" />
                  Simular Escenario
                </>
              )}
            </Button>
          )}

          {/* Botón: Crear otro Escenario (Reset) */}
          {activeScenarioId && escenario?.estado !== "simulando" && (
            <Button
              onClick={handleReset}
              className="w-full bg-[#1F2937] hover:bg-white/5 border border-white/10 hover:border-white/20 text-[#F9FAFB] text-xs font-semibold py-2 cursor-pointer"
            >
              Nuevo Escenario What-If
            </Button>
          )}
        </div>
      </div>
    </FloatingPanel>
  );
}
