"use client";

import React from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";
import { Bell } from "lucide-react";

export default function RecentActivityStrip({ data }: { data: OverviewData['alertas'] }) {
  return (
    <div className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl px-6 py-4 shadow-sm flex items-center gap-6">
      
      <div className="flex items-center gap-3 shrink-0 border-r border-white/5 pr-6">
        <Bell size={16} className="text-[#9CA3AF]" />
        <span className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider">Actividad Reciente</span>
      </div>

      <div className="flex-1 flex items-center gap-8 overflow-hidden">
        {data.recientes.length > 0 ? (
          data.recientes.slice(0, 3).map((alerta) => (
            <div key={alerta.id} className="flex items-center gap-2 shrink-0 max-w-[350px]">
              <div className={`w-2 h-2 rounded-full shrink-0 ${alerta.severidad === 'critical' ? 'bg-[#EF4444]' : 'bg-[#F59E0B]'}`}></div>
              <span className="text-sm font-medium text-white truncate">{alerta.tipo}</span>
              <span className="text-sm text-[#9CA3AF] truncate">— {alerta.descripcion}</span>
            </div>
          ))
        ) : (
          <div className="text-sm text-[#9CA3AF] italic">No hay alertas recientes en este municipio.</div>
        )}
      </div>
      
    </div>
  );
}
