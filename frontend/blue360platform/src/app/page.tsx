"use client";

import React, { useState, useEffect } from "react";
import { useUIStore } from "@/store/uiStore";
import PressureGauge from "@/components/scada/PressureGauge";
import StatusIndicator from "@/components/scada/StatusIndicator";
import ValveControl from "@/components/scada/ValveControl";
import TankLevel from "@/components/scada/TankLevel";
import MetricTile from "@/components/scada/MetricTile";
import FloatingPanel from "@/components/scada/FloatingPanel";
import { Slider } from "@/components/ui/slider";

// Cabina de Operaciones y Demostración Interactiva de Componentes SCADA (Fase 2)
export default function CockpitPage() {
  const { setCursorCoords, setAlarmCount } = useUIStore();
  
  // Estados interactivos para pruebas en tiempo real
  const [tankVal, setTankVal] = useState(3.2);
  const [pressureVal, setPressureVal] = useState(22.4);

  // Capturar coordenadas del cursor del operador para animar el StatusBar
  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    
    // Convertir píxeles relativos a coordenadas reales simuladas en Cereté, Córdoba
    const lat = 8.8842 + (1 - y / rect.height) * 0.015;
    const lon = -75.7924 + (x / rect.width) * 0.025;
    
    setCursorCoords({ lat, lon });
  };

  // Sincronizar el contador global de alarmas en el StatusBar según los valores interactivos
  useEffect(() => {
    let alarms = 0;
    if (tankVal <= 0.8 || tankVal >= 4.5) alarms += 1;
    if (pressureVal < 10 || pressureVal > 35) alarms += 1;
    setAlarmCount(alarms);
  }, [tankVal, pressureVal, setAlarmCount]);

  return (
    <div 
      onMouseMove={handleMouseMove}
      className="w-full h-full bg-[#0A0E1A] p-6 flex flex-col relative overflow-hidden"
    >
      {/* Cabecera del Dashboard */}
      <div className="flex flex-col gap-1 mb-6">
        <h1 className="text-xl font-bold tracking-tight text-[#06B6D4] uppercase">
          Cabina de Control de Operaciones Virtuales
        </h1>
        <p className="text-xs text-[#9CA3AF]">
          Demostración interactiva de instrumentación del Gemelo Digital. Mueve el mouse sobre la pantalla para simular geolocalización.
        </p>
      </div>

      {/* Fila 1: Tarjetas de Métricas de Alta Densidad (MetricTile - R13) */}
      <div className="flex flex-wrap gap-4 mb-6">
        <MetricTile
          title="Presión Promedio Red"
          value={pressureVal}
          unit="mca"
          delta={1.2}
          deltaType="positive"
          iconName="Gauge"
          sparklineData={[19, 21, 20, 22, 21, 23, 22, 24, pressureVal]}
        />
        <MetricTile
          title="Caudal de Entrada"
          value={152.3}
          unit="L/s"
          delta={-0.8}
          deltaType="positive"
          iconName="Droplet"
          sparklineData={[156, 155, 154, 153, 155, 152, 153, 151, 152.3]}
        />
        <MetricTile
          title="Índice de Agua No Contabilizada"
          value={28.4}
          unit="%"
          delta={0.5}
          deltaType="negative" // Subir IANC es malo
          iconName="AlertCircle"
          sparklineData={[27.2, 27.5, 27.8, 28.1, 28.0, 28.2, 28.3, 28.2, 28.4]}
        />
      </div>

      {/* Fila 2: Cuadrícula principal de visualización e interacción de activos */}
      <div className="flex-1 grid grid-cols-1 md:grid-cols-3 gap-6 items-start overflow-y-auto pr-2 pb-16">
        
        {/* Columna 1: Medición de Presión */}
        <div className="flex flex-col gap-4 items-center rounded-xl border border-white/5 bg-[#111827]/40 p-4">
          <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider self-start">
            Monitoreo Transitorio de Presiones
          </span>
          <div className="flex gap-4 items-center justify-center flex-wrap">
            <PressureGauge value={pressureVal} title="Presión Zona Centro" />
            <PressureGauge value={8.5} title="Presión Zona Norte" />
          </div>
          <div className="w-full px-2 mt-2">
            <span className="text-[9px] text-[#9CA3AF] block mb-1.5 uppercase font-semibold">Simular Presión Zona Centro</span>
            <Slider
              min={0}
              max={60}
              step={0.5}
              value={[pressureVal]}
              onValueChange={(val) => {
                if (Array.isArray(val) && val.length > 0) {
                  setPressureVal(val[0]);
                }
              }}
              className="w-full text-[#06B6D4]"
            />
          </div>
        </div>

        {/* Columna 2: Tanques y Reservorios */}
        <div className="flex flex-col gap-4 items-center rounded-xl border border-white/5 bg-[#111827]/40 p-4 h-full justify-between">
          <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider self-start">
            Estado de Almacenamiento
          </span>
          <TankLevel value={tankVal} title="Tanque Cereté Central" capacity={5.0} maxLevel={4.5} minLevel={0.8} />
          <div className="w-full px-2 mt-2">
            <span className="text-[9px] text-[#9CA3AF] block mb-1.5 uppercase font-semibold">Simular Nivel del Tanque</span>
            <Slider
              min={0}
              max={5.0}
              step={0.1}
              value={[tankVal]}
              onValueChange={(val) => {
                if (Array.isArray(val) && val.length > 0) {
                  setTankVal(val[0]);
                }
              }}
              className="w-full"
            />
          </div>
        </div>

        {/* Columna 3: Telecontrol Virtual de Activos */}
        <div className="flex flex-col gap-4 items-center rounded-xl border border-white/5 bg-[#111827]/40 p-4">
          <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider self-start">
            Telecontrol Operacional (R16, R17)
          </span>
          <div className="flex flex-col gap-4 w-full items-center">
            <ValveControl valveId="VAL-01" initialOpen={true} title="Válvula Sector 1" />
            <ValveControl valveId="VAL-02" initialOpen={false} title="Válvula de Purga" />
          </div>
        </div>

      </div>

      {/* Panel Flotante Arrastrable (FloatingPanel - R13) */}
      <FloatingPanel 
        title="Consola de Mensajes y Diagnóstico" 
        width={340}
        initialPosition={{ x: 100, y: 120 }}
      >
        <div className="flex flex-col gap-3 text-[11px] leading-relaxed">
          <p className="text-[#9CA3AF]">
            Esta consola representa el estado del modelo digital. Puedes arrastrar este panel a cualquier parte de la pantalla.
          </p>
          
          <div className="flex flex-col gap-2 bg-[#0A0E1A]/60 p-2.5 rounded-lg border border-white/5">
            <span className="text-[9px] font-bold text-[#06B6D4] uppercase tracking-widest block mb-1">
              LEDs de Estado en Campo (SCADA)
            </span>
            <div className="grid grid-cols-2 gap-2">
              <StatusIndicator status="normal" label="Motor Bomba 1" tooltipText="Bomba principal funcionando en régimen óptimo." />
              <StatusIndicator status="warning" label="Válvula Purga 3" tooltipText="Presión diferencial levemente elevada." />
              <StatusIndicator status="alarm" label="Presión Crítica" tooltipText="Nivel de presión inferior a 10 mca en Zona Norte." />
              <StatusIndicator status="offline" label="Sensor Caudal 4" tooltipText="Falla de telemetría de campo o desconexión física." />
            </div>
          </div>
          
          <div className="flex items-center gap-1.5 text-[#10B981] font-bold bg-[#10B981]/5 px-2 py-1 rounded border border-[#10B981]/15">
            <span>✓</span>
            <span>Simulador Predictivo Local WASM Inicializado</span>
          </div>
        </div>
      </FloatingPanel>

    </div>
  );
}
