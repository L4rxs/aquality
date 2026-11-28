// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useEffect } from "react";
import { useMapStore } from "@/store/mapStore";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Modificacion } from "@/hooks/useSimulacion";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Trash2, Plus, Info, Settings2, Sliders, PlayCircle } from "lucide-react";

type ModificationFormProps = {
  modificaciones: Modificacion[];
  onAddModificacion: (mod: Modificacion) => void;
  onRemoveModificacion: (index: number) => void;
};

// Formulario de Modificaciones del Gemelo Digital — Fase 6 (R13, R23)
export default function ModificationForm({
  modificaciones,
  onAddModificacion,
  onRemoveModificacion,
}: ModificationFormProps) {
  const { selectedElement } = useMapStore();

  // Estados locales del formulario
  const [tipo, setTipo] = useState<Modificacion["tipo"]>("VALVE_STATUS");
  const [elementoId, setElementId] = useState("");
  
  // Parámetros específicos
  const [nuevoEstado, setNuevoEstado] = useState<"open" | "closed">("closed");
  const [diametro, setDiametro] = useState(150);
  const [demanda, setDemanda] = useState(2.5);
  const [nivelTanque, setNivelTanque] = useState(3.0);
  const [velocidadBomba, setVelocidadBomba] = useState(0.8);
  
  // Adición de tubería
  const [nodoInicio, setNodoInicio] = useState("");
  const [nodoFin, setNodoFin] = useState("");
  const [longitud, setLongitud] = useState(100);

  // INTEGRACIÓN CRÍTICA: Autocompletar elemento_id al hacer clic en el mapa
  useEffect(() => {
    if (selectedElement) {
      console.log(`[AQUALITY] Autocompletando formulario con elemento del mapa: ${selectedElement.id}`);
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setElementId(selectedElement.id);
      
      // Auto-seleccionar tipo en base al tipo de elemento del mapa
      if (selectedElement.type === "tuberia") {
        setTipo("PIPE_STATUS");
      } else if (selectedElement.type === "nodo") {
        // Si el ID contiene tanque o bomba, intentar ajustar
        if (selectedElement.id.toLowerCase().includes("tan") || selectedElement.id.toLowerCase().includes("res")) {
          setTipo("TANK_LEVEL");
        } else if (selectedElement.id.toLowerCase().includes("bom") || selectedElement.id.toLowerCase().includes("pum")) {
          setTipo("PUMP_SPEED");
        } else {
          setTipo("NODE_DEMAND");
        }
      }
    }
  }, [selectedElement]);

  // Manejar adición de la modificación
  const handleAdd = () => {
    if (!elementoId && tipo !== "PIPE_ADD") {
      alert("Por favor, especifica el ID del elemento o selecciónalo en el mapa.");
      return;
    }

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    let parametros: Record<string, any> = {};

    switch (tipo) {
      case "VALVE_STATUS":
      case "PIPE_STATUS":
      case "PUMP_STATUS":
        parametros = { nuevo_estado: nuevoEstado };
        break;
      case "PIPE_DIAMETER":
        parametros = { diametro_mm: diametro };
        break;
      case "NODE_DEMAND":
        parametros = { demanda_ls: demanda };
        break;
      case "TANK_LEVEL":
        parametros = { nivel_m: nivelTanque };
        break;
      case "PUMP_SPEED":
        parametros = { velocidad: velocidadBomba };
        break;
      case "PIPE_ADD":
        if (!nodoInicio || !nodoFin) {
          alert("Debes especificar el nodo inicial y final para añadir una tubería.");
          return;
        }
        parametros = {
          nodo_inicio: nodoInicio,
          nodo_fin: nodoFin,
          diametro_mm: diametro,
          longitud_m: longitud,
        };
        break;
    }

    const mod: Modificacion = {
      tipo,
      elemento_id: tipo === "PIPE_ADD" ? `NEW_PIPE_${Date.now().toString().slice(-4)}` : elementoId,
      parametros,
    };

    onAddModificacion(mod);
    
    // Limpiar campos comunes
    if (tipo !== "PIPE_ADD") {
      setElementId("");
    } else {
      setNodoInicio("");
      setNodoFin("");
    }
  };

  // Nombres y etiquetas legibles para los tipos
  const getTipoLabel = (t: Modificacion["tipo"]) => {
    switch (t) {
      case "VALVE_STATUS": return "Estado de Válvula";
      case "PIPE_STATUS": return "Estado de Tubería";
      case "PUMP_STATUS": return "Estado de Bomba";
      case "PIPE_DIAMETER": return "Modificar Diámetro";
      case "NODE_DEMAND": return "Modificar Demanda";
      case "TANK_LEVEL": return "Modificar Nivel Tanque";
      case "PIPE_ADD": return "Añadir Tubería Nueva";
      case "PUMP_SPEED": return "Velocidad de Bomba";
    }
  };

  return (
    <div className="flex flex-col gap-4 select-none">
      {/* 1. Selector de Tipo de Modificación */}
      <div className="flex flex-col gap-1.5">
        <label className="text-xs font-bold text-fg-muted">Tipo de Modificación</label>
        <select
          data-testid="modification-type"
          value={tipo}
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          onChange={(e) => setTipo(e.target.value as any)}
          className="h-9 w-full bg-surface-card border border-fg/10 rounded-lg px-2.5 text-xs text-fg font-sans font-medium focus:outline-none focus:border-steel transition-colors cursor-pointer"
        >
          <option value="VALVE_STATUS" className="bg-surface-card">Estado de Válvula (Abierto/Cerrado)</option>
          <option value="PIPE_STATUS" className="bg-surface-card">Estado de Tubería (Abierto/Cerrado)</option>
          <option value="PUMP_STATUS" className="bg-surface-card">Estado de Bomba (Encendido/Apagado)</option>
          <option value="PIPE_DIAMETER" className="bg-surface-card">Modificar Diámetro (mm)</option>
          <option value="NODE_DEMAND" className="bg-surface-card">Modificar Demanda Nodo (L/s)</option>
          <option value="TANK_LEVEL" className="bg-surface-card">Modificar Nivel Tanque (m)</option>
          <option value="PUMP_SPEED" className="bg-surface-card">Velocidad de Bomba (0 - 1.0)</option>
          <option value="PIPE_ADD" className="bg-surface-card">Añadir Nueva Tubería</option>
        </select>
      </div>

      {/* 2. ID del Elemento o Inputs específicos */}
      {tipo !== "PIPE_ADD" ? (
        <div className="flex flex-col gap-1.5">
          <label className="text-xs font-bold text-fg-muted">ID del Elemento afectado</label>
          <div className="flex gap-2">
            <Input
              data-testid="element-id"
              placeholder="Ej: VAL-01 o N-101 (o clic en mapa)"
              value={elementoId}
              onChange={(e) => setElementId(e.target.value)}
              className="flex-1 bg-surface-base/40 border-fg/10 text-xs text-fg h-9 focus-visible:ring-status-info"
            />
            {selectedElement && (
              <Button
                type="button"
                onClick={() => setElementId(selectedElement.id)}
                className="bg-status-info/10 border border-status-info/20 text-status-info hover:bg-status-info/20 text-xs font-semibold px-2.5 h-9"
              >
                Mapa
              </Button>
            )}
          </div>
        </div>
      ) : (
        /* Formulario para añadir tubería */
        <div className="grid grid-cols-2 gap-3 bg-surface-base/20 border border-fg/5 p-3 rounded-lg">
          <div className="flex flex-col gap-1.5 col-span-2">
            <span className="text-xs font-bold text-steel">Trazado Tubería</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs font-bold text-fg-muted">Nodo Inicio</span>
            <Input
              placeholder="N-101"
              value={nodoInicio}
              onChange={(e) => setNodoInicio(e.target.value)}
              className="bg-surface-base/40 border-fg/10 text-xs h-8 text-fg"
            />
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs font-bold text-fg-muted">Nodo Fin</span>
            <Input
              placeholder="N-120"
              value={nodoFin}
              onChange={(e) => setNodoFin(e.target.value)}
              className="bg-surface-base/40 border-fg/10 text-xs h-8 text-fg"
            />
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs font-bold text-fg-muted">Longitud (m)</span>
            <Input
              type="number"
              value={longitud}
              onChange={(e) => setLongitud(parseFloat(e.target.value) || 100)}
              className="bg-surface-base/40 border-fg/10 text-xs h-8 text-fg"
            />
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs font-bold text-fg-muted">Diámetro (mm)</span>
            <Input
              type="number"
              value={diametro}
              onChange={(e) => setDiametro(parseInt(e.target.value) || 150)}
              className="bg-surface-base/40 border-fg/10 text-xs h-8 text-fg"
            />
          </div>
        </div>
      )}

      {/* 3. Parámetros e Controles Dinámicos */}
      <div className="bg-surface-base/10 border border-fg/5 p-3 rounded-lg">
        {/* Toggle Estado ( VALVE_STATUS, PIPE_STATUS, PUMP_STATUS ) */}
        {["VALVE_STATUS", "PIPE_STATUS", "PUMP_STATUS"].includes(tipo) && (
          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-bold text-fg-muted">Establecer Nuevo Estado</span>
            <div className="grid grid-cols-2 gap-2 mt-1">
              <Button
                type="button"
                onClick={() => setNuevoEstado("open")}
                className={`text-xs font-semibold py-1.5 h-8 ${
                  nuevoEstado === "open"
                    ? "bg-fg text-surface-base hover:bg-fg"
                    : "bg-fg/5 border border-fg/10 text-fg-muted hover:bg-fg/10"
                }`}
              >
                Abierto / Activo
              </Button>
              <Button
                type="button"
                onClick={() => setNuevoEstado("closed")}
                className={`text-xs font-semibold py-1.5 h-8 ${
                  nuevoEstado === "closed"
                    ? "bg-status-alarm text-fg hover:bg-status-alarm"
                    : "bg-fg/5 border border-fg/10 text-fg-muted hover:bg-fg/10"
                }`}
              >
                Cerrado / Inactivo
              </Button>
            </div>
          </div>
        )}

        {/* Diámetro Tubería ( PIPE_DIAMETER ) */}
        {tipo === "PIPE_DIAMETER" && (
          <div className="flex flex-col gap-2">
            <div className="flex justify-between items-center">
              <span className="text-xs font-bold text-fg-muted">Diámetro Tubería</span>
              <span className="text-xs font-bold tabular-nums text-status-warning">{diametro} mm</span>
            </div>
            <Slider
              min={50}
              max={400}
              step={10}
              value={[diametro]}
              onValueChange={(val) => setDiametro((val as number[])[0])}
              className="mt-1"
            />
          </div>
        )}

        {/* Demanda de Nodo ( NODE_DEMAND ) */}
        {tipo === "NODE_DEMAND" && (
          <div className="flex flex-col gap-2">
            <div className="flex justify-between items-center">
              <span className="text-xs font-bold text-fg-muted">Demanda del Nodo</span>
              <span className="text-xs font-bold tabular-nums text-status-warning">{demanda.toFixed(1)} L/s</span>
            </div>
            <Slider
              min={0}
              max={30}
              step={0.5}
              value={[demanda]}
              onValueChange={(val) => setDemanda((val as number[])[0])}
              className="mt-1"
            />
          </div>
        )}

        {/* Nivel de Tanque ( TANK_LEVEL ) */}
        {tipo === "TANK_LEVEL" && (
          <div className="flex flex-col gap-2">
            <div className="flex justify-between items-center">
              <span className="text-xs font-bold text-fg-muted">Nivel del Tanque</span>
              <span className="text-xs font-bold tabular-nums text-status-warning">{nivelTanque.toFixed(1)} m</span>
            </div>
            <Slider
              min={0}
              max={5}
              step={0.1}
              value={[nivelTanque]}
              onValueChange={(val) => setNivelTanque((val as number[])[0])}
              className="mt-1"
            />
          </div>
        )}

        {/* Velocidad de Bomba ( PUMP_SPEED ) */}
        {tipo === "PUMP_SPEED" && (
          <div className="flex flex-col gap-2">
            <div className="flex justify-between items-center">
              <span className="text-xs font-bold text-fg-muted">Velocidad Relativa Bomba</span>
              <span className="text-xs font-bold tabular-nums text-status-warning">{Math.round(velocidadBomba * 100)} %</span>
            </div>
            <Slider
              min={0}
              max={1}
              step={0.05}
              value={[velocidadBomba]}
              onValueChange={(val) => setVelocidadBomba((val as number[])[0])}
              className="mt-1"
            />
          </div>
        )}
      </div>

      {/* 4. Botón Agregar */}
      <Button
        onClick={handleAdd}
        className="w-full bg-status-info hover:bg-status-info/90 text-xs font-semibold py-1.5 flex items-center justify-center gap-1.5 select-none cursor-pointer"
      >
        <Plus className="h-4 w-4" />
        Agregar Modificación
      </Button>

      {/* 5. Lista de Modificaciones añadidas */}
      {modificaciones.length > 0 && (
        <div className="mt-2 border-t border-fg/5 pt-3">
          <span className="text-xs font-bold text-fg-muted block mb-2 select-none">
            Modificaciones Añadidas ({modificaciones.length})
          </span>
          <div className="flex flex-col gap-1.5 max-h-36 overflow-y-auto pr-1 no-scrollbar select-text">
            {modificaciones.map((mod, index) => (
              <div
                key={index}
                className="flex items-center justify-between p-2 rounded bg-fg/5 border border-fg/5 text-xs leading-relaxed"
              >
                <div className="flex flex-col gap-0.5 truncate pr-2">
                  <span className="font-bold text-status-info">
                    {getTipoLabel(mod.tipo)}
                  </span>
                  <span className="text-fg tabular-nums text-xs truncate">
                    Elemento: <b>{mod.elemento_id}</b>
                    {mod.tipo === "VALVE_STATUS" || mod.tipo === "PIPE_STATUS" || mod.tipo === "PUMP_STATUS" ? (
                      <span> ➔ {mod.parametros.nuevo_estado === "open" ? "Abierto" : "Cerrado"}</span>
                    ) : mod.tipo === "PIPE_DIAMETER" ? (
                      <span> ➔ {mod.parametros.diametro_mm} mm</span>
                    ) : mod.tipo === "NODE_DEMAND" ? (
                      <span> ➔ {mod.parametros.demanda_ls} L/s</span>
                    ) : mod.tipo === "TANK_LEVEL" ? (
                      <span> ➔ {mod.parametros.nivel_m} m</span>
                    ) : mod.tipo === "PUMP_SPEED" ? (
                      <span> ➔ {Math.round(mod.parametros.velocidad * 100)}%</span>
                    ) : (
                      <span> ➔ {mod.parametros.nodo_inicio} a {mod.parametros.nodo_fin}</span>
                    )}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => onRemoveModificacion(index)}
                  className="p-1 rounded hover:bg-fg/10 text-fg-muted hover:text-status-alarm transition-colors shrink-0"
                  title="Eliminar Modificación"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
