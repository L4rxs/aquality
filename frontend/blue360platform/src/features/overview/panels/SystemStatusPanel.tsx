"use client";

import React from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";
import { ArrowDown } from "lucide-react";

export default function SystemStatusPanel({ data }: { data: OverviewData }) {
  const formatDate = (isoString: string | null) => {
    if (!isoString) return "No hay datos";
    return new Date(isoString).toLocaleDateString('es-ES', { 
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'
    });
  };

  return (
    <div className="flex flex-col gap-6 h-full">
      
      {/* Network Status Card */}
      <div className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-6 flex-1 shadow-sm">
        <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-6">Estado de Red</h3>
        
        <div className="grid grid-cols-2 gap-4">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-[#10B981]"></div>
            <div>
              <div className="text-xl font-medium text-white">{data.red.sensores_ok}</div>
              <div className="text-[10px] text-[#9CA3AF] uppercase">Operativos</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-[#F59E0B]"></div>
            <div>
              <div className="text-xl font-medium text-white">{data.red.sensores_parcial}</div>
              <div className="text-[10px] text-[#9CA3AF] uppercase">Falla Parcial</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-[#6B7280]"></div>
            <div>
              <div className="text-xl font-medium text-white">{data.red.sensores_sin_datos}</div>
              <div className="text-[10px] text-[#9CA3AF] uppercase">Sin Datos</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-[#EF4444]"></div>
            <div>
              <div className="text-xl font-medium text-white">{data.red.sensores_offline}</div>
              <div className="text-[10px] text-[#9CA3AF] uppercase">Offline</div>
            </div>
          </div>
        </div>
      </div>

      {/* AI & Operaciones Card */}
      <div className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-6 flex-1 shadow-sm flex flex-col justify-between">
        <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-4">IA & Operaciones</h3>
        
        <div className="space-y-4">
          <div className="flex justify-between items-center pb-3 border-b border-white/5">
            <div className="flex items-center gap-2">
              <div className={`w-1.5 h-1.5 rounded-full ${data.modelado.modelo_entrenado ? 'bg-[#10B981]' : 'bg-[#F59E0B]'}`}></div>
              <span className="text-sm text-white">{data.modelado.modelo_entrenado ? 'N-HiTS: Entrenado' : 'Modelo Pendiente'}</span>
            </div>
            <span className="text-xs text-[#10B981] font-medium">{data.modelado.simulaciones_exitosas_pct}%</span>
          </div>
          
          <div className="flex justify-between items-center pb-3 border-b border-white/5">
            <span className="text-xs text-[#9CA3AF]">Última Simulación</span>
            <span className="text-xs text-white">{formatDate(data.modelado.ultima_simulacion)}</span>
          </div>

          <div className="flex justify-between items-center">
            <span className="text-xs text-[#9CA3AF]">Consumo Semanal</span>
            <div className="flex items-center gap-2">
              <span className="text-sm text-white">{data.bombas.consumo_kwh.toLocaleString()} kWh</span>
              {data.bombas.ahorro_kwh > 0 && (
                <span className="text-[10px] text-[#10B981] flex items-center bg-[#10B981]/10 px-1 rounded">
                  <ArrowDown size={10} className="mr-0.5" /> {(data.bombas.ahorro_kwh / 1000).toFixed(1)}k
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

    </div>
  );
}
