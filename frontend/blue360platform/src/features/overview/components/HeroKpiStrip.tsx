"use client";

import React, { useState, useEffect } from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";
import { motion, AnimatePresence, useMotionValue, useTransform, animate } from "framer-motion";
import { Droplet, Activity, Brain, BellRing, ArrowUp, ArrowDown } from "lucide-react";

const AnimatedNumber = ({ value, format = (v: number) => v.toFixed(1) }: { value: number, format?: (v: number) => string }) => {
  const count = useMotionValue(0);
  const rounded = useTransform(count, (latest) => format(latest));

  useEffect(() => {
    const controls = animate(count, value, { duration: 1.2, ease: "easeOut" });
    return controls.stop;
  }, [value, count]);

  return <motion.span>{rounded}</motion.span>;
};

export default function HeroKpiStrip({ data }: { data: OverviewData }) {
  const [activeTooltip, setActiveTooltip] = useState<number | null>(null);

  // Close tooltip on click outside (simplified for this component)
  useEffect(() => {
    const handleClick = () => setActiveTooltip(null);
    window.addEventListener("click", handleClick);
    return () => window.removeEventListener("click", handleClick);
  }, []);

  return (
    <div className="flex flex-col lg:flex-row items-center justify-between bg-[#111827] rounded-xl border border-white/5 relative">
      
      {/* 1. IANC */}
      <motion.div 
        whileHover={{ backgroundColor: "rgba(255,255,255,0.03)" }}
        onClick={(e) => { e.stopPropagation(); setActiveTooltip(activeTooltip === 1 ? null : 1); }}
        className="group flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-4 cursor-pointer relative"
      >
        <motion.div whileHover={{ scale: 1.1 }} className="w-10 h-10 rounded-full bg-[#06B6D4]/10 border border-[#06B6D4]/20 flex items-center justify-center shrink-0">
          <Droplet size={20} className="text-[#06B6D4]" />
        </motion.div>
        <div>
          <div className="metric-value text-3xl font-light text-white tracking-tight flex items-baseline gap-1">
            {data.sin_datos ? <span>—</span> : <><AnimatedNumber value={data.ianc_pct} />%</>}
          </div>
          <div className="flex items-center gap-2 mt-0.5">
            <div className="text-[10px] font-medium text-[#9CA3AF] uppercase tracking-wider">IANC</div>
            {data.sin_datos ? (
              <div className="text-[9px] px-1.5 py-0.5 rounded font-bold bg-white/5 text-gray-400">
                sin datos
              </div>
            ) : (
              <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.3 }}
                className={`text-[9px] px-1.5 py-0.5 rounded font-bold flex items-center gap-0.5 ${data.ianc_delta < 0 ? 'bg-green-500/10 text-green-500' : 'bg-red-500/10 text-red-500'}`}
              >
                {data.ianc_delta < 0 ? <ArrowDown size={10} /> : <ArrowUp size={10} />}
                {Math.abs(data.ianc_delta)}% vs ayer
              </motion.div>
            )}
          </div>
        </div>

        <AnimatePresence>
          {activeTooltip === 1 && (
            <motion.div 
              initial={{ opacity: 0, y: -10, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -10, scale: 0.95 }}
              className="absolute top-full left-0 mt-2 bg-[#1E293B] border border-white/10 p-4 rounded-xl shadow-2xl z-50 w-64"
            >
              <div className="text-xs text-gray-400 mb-2">Tendencia IANC (7 días)</div>
              <div className="h-12 w-full flex items-end justify-between gap-1">
                {data.balance.historial_7d.map((v, i) => {
                  const max = Math.max(...data.balance.historial_7d);
                  const min = Math.min(...data.balance.historial_7d);
                  const h = ((v - min) / (max - min)) * 100;
                  return (
                    <motion.div 
                      key={i} 
                      initial={{ height: 0 }}
                      animate={{ height: `${Math.max(10, h)}%` }}
                      className="w-full bg-[#06B6D4]/50 rounded-t-sm" 
                    />
                  );
                })}
              </div>
              <div className="flex justify-between text-[10px] text-gray-500 mt-1">
                <span>Hace 7d</span>
                <span>Hoy</span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      {/* 2. Demanda */}
      <motion.div 
        whileHover={{ backgroundColor: "rgba(255,255,255,0.03)" }}
        onClick={(e) => { e.stopPropagation(); setActiveTooltip(activeTooltip === 2 ? null : 2); }}
        className="group flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-4 cursor-pointer relative"
      >
        <motion.div whileHover={{ scale: 1.1 }} className="w-10 h-10 rounded-full bg-[#8B5CF6]/10 border border-[#8B5CF6]/20 flex items-center justify-center shrink-0">
          <Activity size={20} className="text-[#8B5CF6]" />
        </motion.div>
        <div>
          <div className="metric-value text-3xl font-light text-white tracking-tight flex items-baseline gap-1">
            {data.sin_datos ? <span>—</span> : <><AnimatedNumber value={data.demanda_actual_lps} /> <span className="text-sm text-gray-500">L/s</span></>}
          </div>
          <div className="flex items-center gap-2 mt-0.5">
            <div className="text-[10px] font-medium text-[#9CA3AF]">Demanda Actual</div>
            <div className={`text-[9px] px-1.5 py-0.5 rounded font-bold flex items-center gap-0.5 bg-white/5 text-gray-400`}>
              {data.demanda_tendencia === 'up' ? <ArrowUp size={10} className="text-amber-500" /> : <ArrowDown size={10} className="text-blue-500" />}
              N-HiTS 24h
            </div>
          </div>
        </div>
      </motion.div>

      {/* 3. IA Precisión */}
      <motion.div 
        whileHover={{ backgroundColor: "rgba(255,255,255,0.03)" }}
        onClick={(e) => { e.stopPropagation(); setActiveTooltip(activeTooltip === 3 ? null : 3); }}
        className="group flex-1 w-full flex items-center gap-4 px-6 border-b lg:border-b-0 lg:border-r border-white/5 py-4 lg:py-4 cursor-pointer relative"
      >
        <motion.div whileHover={{ scale: 1.1 }} className="w-10 h-10 rounded-full bg-[#10B981]/10 border border-[#10B981]/20 flex items-center justify-center shrink-0">
          <Brain size={20} className="text-[#10B981]" />
        </motion.div>
        <div>
          <div className="metric-value text-3xl font-light text-white tracking-tight flex items-baseline gap-1">
            {data.ia.ia_sin_datos ? <span>—</span> : <><AnimatedNumber value={data.ia_precision_mape} />%</>}
          </div>
          <div className="flex items-center gap-2 mt-0.5">
            <div className="text-[10px] font-medium text-[#9CA3AF]">Precisión IA</div>
            <div className="text-[9px] px-1.5 py-0.5 rounded font-bold bg-[#10B981]/10 text-[#10B981]">
              N-HiTS + STUMPY
            </div>
          </div>
        </div>
      </motion.div>

      {/* 4. Alertas */}
      <motion.div 
        whileHover={{ backgroundColor: "rgba(255,255,255,0.03)" }}
        onClick={(e) => { e.stopPropagation(); setActiveTooltip(activeTooltip === 4 ? null : 4); }}
        className="group flex-1 w-full flex items-center gap-4 px-6 py-4 lg:py-4 cursor-pointer relative rounded-r-xl"
      >
        <motion.div whileHover={{ scale: 1.1 }} className="w-10 h-10 rounded-full bg-[#EF4444]/10 border border-[#EF4444]/20 flex items-center justify-center shrink-0 relative">
          <BellRing size={20} className="text-[#EF4444]" />
          {data.alertas.nuevas_24h > 0 && (
            <div className="absolute -top-1 -right-1 w-3 h-3 bg-[#EF4444] rounded-full border-2 border-[#111827] animate-ping" />
          )}
        </motion.div>
        <div>
          <div className="metric-value text-3xl font-light text-white tracking-tight">
            <AnimatedNumber value={data.alertas.activas} format={(v) => Math.round(v).toString()} />
          </div>
          <div className="flex items-center gap-2 mt-0.5">
            <div className="text-[10px] font-medium text-[#9CA3AF]">Alertas Activas</div>
            {data.alertas.nuevas_24h > 0 && (
              <div className="text-[9px] px-1.5 py-0.5 rounded font-bold bg-white/5 text-gray-300">
                {data.alertas.nuevas_24h} nuevas hoy
              </div>
            )}
          </div>
        </div>
      </motion.div>

    </div>
  );
}
