"use client";

import React from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";

export default function WaterBalancePanel({ data }: { data: OverviewData['balance'] }) {
  return (
    <div className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-8 flex-1 shadow-sm flex flex-col justify-between h-full">
      
      <div className="flex justify-between items-start mb-12">
        <div>
          <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-2">Balance Hídrico (IANC)</h3>
          <div className="flex items-baseline gap-3">
            <span className="text-7xl font-light text-white tracking-tighter">{data.ianc_pct}%</span>
            <span className="text-sm font-medium text-[#EF4444] bg-[#EF4444]/10 px-2 py-0.5 rounded">Alta Prioridad</span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-1">Caudal Mínimo Nocturno</div>
          <div className="text-2xl font-light text-white">{data.cmn_l_con_dia} <span className="text-xs text-[#9CA3AF]">L/con/día</span></div>
        </div>
      </div>

      <div className="space-y-6">
        {/* Horizontal Stacked Bar */}
        <div className="w-full h-4 rounded-full overflow-hidden flex bg-white/5">
          <div 
            className="h-full bg-[#06B6D4] transition-all duration-1000" 
            style={{ width: `${data.perdidas_reales_pct}%` }}
            title={`Pérdidas Reales: ${data.perdidas_reales_pct}%`}
          />
          <div 
            className="h-full bg-[#8B5CF6] transition-all duration-1000" 
            style={{ width: `${data.perdidas_aparentes_pct}%` }}
            title={`Pérdidas Aparentes: ${data.perdidas_aparentes_pct}%`}
          />
          <div 
            className="h-full bg-[#4B5563] transition-all duration-1000" 
            style={{ width: `${data.consumo_autorizado_pct}%` }}
            title={`Consumo Autorizado: ${data.consumo_autorizado_pct}%`}
          />
        </div>

        {/* Legend */}
        <div className="grid grid-cols-3 gap-4 pt-4 border-t border-white/5">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <div className="w-2 h-2 rounded-full bg-[#06B6D4]"></div>
              <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Pérdidas Reales</span>
            </div>
            <div className="text-xl font-light text-white">{data.perdidas_reales_pct}%</div>
          </div>
          <div>
            <div className="flex items-center gap-2 mb-1">
              <div className="w-2 h-2 rounded-full bg-[#8B5CF6]"></div>
              <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Pérdidas Aparentes</span>
            </div>
            <div className="text-xl font-light text-white">{data.perdidas_aparentes_pct}%</div>
          </div>
          <div>
            <div className="flex items-center gap-2 mb-1">
              <div className="w-2 h-2 rounded-full bg-[#4B5563]"></div>
              <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Consumo Autorizado</span>
            </div>
            <div className="text-xl font-light text-white">{data.consumo_autorizado_pct}%</div>
          </div>
        </div>
      </div>

    </div>
  );
}
