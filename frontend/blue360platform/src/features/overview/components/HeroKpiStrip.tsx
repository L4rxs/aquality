"use client";

import React from "react";
import ProgressArc from "./ProgressArc";
import { OverviewData } from "@/hooks/useOverviewDashboard";

export default function HeroKpiStrip({ data }: { data: OverviewData }) {
  const totalSensors = data.red.sensores_ok + data.red.sensores_parcial + data.red.sensores_sin_datos + data.red.sensores_offline;
  
  return (
    <div className="flex flex-col lg:flex-row items-center justify-between bg-[#111827] rounded-xl border border-white/[0.02] px-2 py-2 shadow-sm">
      
      {/* Sensores */}
      <div className="flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-2">
        <div className="w-10 h-10 rounded-full bg-[#10B981]/10 flex items-center justify-center shrink-0">
          <div className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse"></div>
        </div>
        <div>
          <div className="text-3xl font-light text-white tracking-tight">{totalSensors}</div>
          <div className="text-[10px] font-medium text-[#9CA3AF] uppercase tracking-wider mt-0.5">Sensores Online</div>
        </div>
      </div>

      {/* Almacenamiento */}
      <div className="flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-2">
        <div className="shrink-0 relative flex items-center justify-center">
          <ProgressArc value={data.tanques.almacenamiento_pct} color="#06B6D4" size={40} strokeWidth={3} />
        </div>
        <div>
          <div className="text-3xl font-light text-white tracking-tight">{data.tanques.almacenamiento_pct}%</div>
          <div className="text-[10px] font-medium text-[#9CA3AF] uppercase tracking-wider mt-0.5">Almacenamiento</div>
        </div>
      </div>

      {/* Eficiencia Bombas */}
      <div className="flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-2">
        <div className="shrink-0 relative flex items-center justify-center">
          <ProgressArc value={data.bombas.eficiencia_promedio} color="#06B6D4" size={40} strokeWidth={3} />
        </div>
        <div>
          <div className="text-3xl font-light text-white tracking-tight">{data.bombas.eficiencia_promedio}%</div>
          <div className="text-[10px] font-medium text-[#9CA3AF] uppercase tracking-wider mt-0.5">Eficiencia Bombas</div>
        </div>
      </div>

      {/* Alertas */}
      <div className="flex-1 w-full flex items-center gap-4 px-6 py-4 lg:py-2">
        <div className="w-10 h-10 rounded-full bg-[#F59E0B]/10 flex items-center justify-center shrink-0">
          <div className="w-2 h-2 rounded-full bg-[#F59E0B]"></div>
        </div>
        <div>
          <div className="text-3xl font-light text-white tracking-tight">{data.alertas.activas}</div>
          <div className="text-[10px] font-medium text-[#9CA3AF] uppercase tracking-wider mt-0.5">Alertas Activas</div>
        </div>
      </div>

    </div>
  );
}
