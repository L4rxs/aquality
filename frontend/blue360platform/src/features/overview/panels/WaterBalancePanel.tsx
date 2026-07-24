"use client";

import React, { useState } from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";
import { motion, AnimatePresence } from "framer-motion";
import { Droplet, X, ArrowRight, BrainCircuit } from "lucide-react";

export default function WaterBalancePanel({ data }: { data: OverviewData['balance'] }) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Sparkline data preparation (with fallback for older API responses)
  const historial = data?.historial_7d || [0,0,0,0,0,0,0];
  const max = Math.max(...historial);
  const min = Math.min(...historial);
  const pathData = historial.map((val, i) => {
    const x = (i / (historial.length - 1)) * 100;
    const y = 100 - (((val - min) / (max - min)) * 100);
    return `${i === 0 ? 'M' : 'L'} ${x} ${y}`;
  }).join(' ');

  return (
    <>
      <AnimatePresence>
        {!isExpanded && (
          <motion.div 
            layoutId="water-balance-panel"
            onClick={() => setIsExpanded(true)}
            whileHover={{ scale: 1.02, boxShadow: "0 0 30px rgba(6,182,212,0.15)" }}
            className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-8 flex-1 shadow-sm flex flex-col justify-between h-full cursor-pointer group relative overflow-hidden"
          >
            <div className="absolute inset-0 bg-gradient-to-br from-[#06B6D4]/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
            
            <div className="flex justify-between items-start mb-12 relative z-10">
              <div>
                <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-2 flex items-center gap-2">
                  <Droplet size={14} className="text-[#06B6D4]" />
                  Balance Hídrico (IANC)
                </h3>
                <div className="flex items-baseline gap-3">
                  <span className="text-7xl font-light text-white tracking-tighter">{data.ianc_pct}%</span>
                  <span className={`text-sm font-medium px-2 py-0.5 rounded ${data.ianc_pct > 30 ? 'bg-[#EF4444]/10 text-[#EF4444]' : 'bg-[#F59E0B]/10 text-[#F59E0B]'}`}>
                    {data.ianc_pct > 30 ? 'Crítico' : 'Atención'}
                  </span>
                </div>
              </div>
              <div className="text-right">
                <div className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider mb-1">Caudal Nocturno</div>
                <div className="text-2xl font-light text-white">{data.cmn_l_con_dia} <span className="text-xs text-[#9CA3AF]">L/c/d</span></div>
              </div>
            </div>

            <div className="space-y-6 relative z-10">
              {/* Horizontal Stacked Bar */}
              <div className="w-full h-4 rounded-full overflow-hidden flex bg-white/5">
                <motion.div 
                  initial={{ width: 0 }} animate={{ width: `${data.perdidas_reales_pct}%` }} transition={{ duration: 1, ease: "easeOut" }}
                  className="h-full bg-[#06B6D4]" 
                />
                <motion.div 
                  initial={{ width: 0 }} animate={{ width: `${data.perdidas_aparentes_pct}%` }} transition={{ duration: 1, ease: "easeOut", delay: 0.2 }}
                  className="h-full bg-[#8B5CF6]" 
                />
                <motion.div 
                  initial={{ width: 0 }} animate={{ width: `${data.consumo_autorizado_pct}%` }} transition={{ duration: 1, ease: "easeOut", delay: 0.4 }}
                  className="h-full bg-[#4B5563]" 
                />
              </div>

              {/* Legend */}
              <div className="grid grid-cols-3 gap-4 pt-4 border-t border-white/5">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-2 h-2 rounded-full bg-[#06B6D4]"></div>
                    <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Reales</span>
                  </div>
                  <div className="text-xl font-light text-white">{data.perdidas_reales_pct}%</div>
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-2 h-2 rounded-full bg-[#8B5CF6]"></div>
                    <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Aparentes</span>
                  </div>
                  <div className="text-xl font-light text-white">{data.perdidas_aparentes_pct}%</div>
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-2 h-2 rounded-full bg-[#4B5563]"></div>
                    <span className="text-[10px] font-bold text-[#9CA3AF] uppercase">Autorizado</span>
                  </div>
                  <div className="text-xl font-light text-white">{data.consumo_autorizado_pct}%</div>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {isExpanded && (
          <motion.div 
            layoutId="water-balance-panel"
            className="absolute inset-4 z-50 bg-[#0A0E1A]/95 backdrop-blur-xl border border-white/10 rounded-2xl flex flex-col overflow-hidden shadow-2xl p-8"
          >
            <div className="flex justify-between items-start mb-8">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-xl bg-[#06B6D4]/10 border border-[#06B6D4]/20 flex items-center justify-center">
                  <Droplet size={24} className="text-[#06B6D4]" />
                </div>
                <div>
                  <h2 className="text-2xl font-bold text-white">Análisis de Balance Hídrico</h2>
                  <p className="text-[#9CA3AF]">Índice de Agua No Contabilizada y Desglose de Pérdidas</p>
                </div>
              </div>
              <button onClick={() => setIsExpanded(false)} className="w-10 h-10 rounded-lg bg-white/5 flex items-center justify-center hover:bg-white/10 transition-colors">
                <X size={20} className="text-[#9CA3AF]" />
              </button>
            </div>

            <div className="flex flex-col lg:flex-row gap-8 flex-1 overflow-y-auto pr-2">
              <div className="flex-1 flex flex-col gap-6">
                <div className="bg-white/5 border border-white/5 p-6 rounded-xl relative overflow-hidden">
                  <div className="flex justify-between items-end mb-6 relative z-10">
                    <div>
                      <div className="text-[10px] text-[#9CA3AF] uppercase tracking-wider mb-1">IANC Actual</div>
                      <div className="text-5xl font-light text-white">{data.ianc_pct}%</div>
                    </div>
                    <div className="text-right">
                      <div className="text-[10px] text-[#9CA3AF] uppercase tracking-wider mb-1">Variación 7d</div>
                      <div className="text-xl font-medium text-red-500">+2.1%</div>
                    </div>
                  </div>
                  
                  {/* Sparkline */}
                  <div className="h-24 w-full relative z-10 mt-4">
                    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="w-full h-full overflow-visible">
                      <motion.path 
                        d={pathData} 
                        fill="none" 
                        stroke="#06B6D4" 
                        strokeWidth="2"
                        initial={{ pathLength: 0 }}
                        animate={{ pathLength: 1 }}
                        transition={{ duration: 1.5, ease: "easeInOut" }}
                      />
                      {/* Plot points */}
                      {data.historial_7d.map((val, i) => (
                        <motion.circle 
                          key={i}
                          initial={{ opacity: 0, scale: 0 }}
                          animate={{ opacity: 1, scale: 1 }}
                          transition={{ delay: 1 + (i * 0.1) }}
                          cx={(i / (data.historial_7d.length - 1)) * 100}
                          cy={100 - (((val - min) / (max - min)) * 100)}
                          r="1.5"
                          fill="#111827"
                          stroke="#06B6D4"
                          strokeWidth="1"
                        />
                      ))}
                    </svg>
                  </div>
                </div>

                <div className="bg-white/5 border border-white/5 p-6 rounded-xl flex-1">
                  <h4 className="text-sm font-bold text-white mb-6 flex items-center gap-2">
                    <BrainCircuit size={16} className="text-[#8B5CF6]" />
                    Insights de IA (N-HiTS)
                  </h4>
                  <div className="space-y-4">
                    {(data?.recomendaciones || []).map((rec, i) => (
                      <motion.div 
                        initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.2 + (i * 0.1) }}
                        key={i} className="flex items-start gap-3 bg-white/5 p-4 rounded-lg"
                      >
                        <ArrowRight size={16} className="text-[#06B6D4] mt-0.5 shrink-0" />
                        <p className="text-sm text-gray-300 leading-relaxed">{rec}</p>
                      </motion.div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex-[0.8] bg-white/5 border border-white/5 p-6 rounded-xl flex flex-col justify-center">
                <h4 className="text-sm font-bold text-white mb-8 text-center">Desglose Volumétrico</h4>
                
                <div className="space-y-8">
                  <div>
                    <div className="flex justify-between text-sm mb-2">
                      <span className="text-[#9CA3AF]">Pérdidas Reales (Fugas)</span>
                      <span className="text-white font-medium">{data.perdidas_reales_pct}%</span>
                    </div>
                    <div className="h-3 bg-white/5 rounded-full overflow-hidden">
                      <motion.div 
                        initial={{ width: 0 }} animate={{ width: `${data.perdidas_reales_pct}%` }} transition={{ duration: 1, delay: 0.2 }}
                        className="h-full bg-[#06B6D4]" 
                      />
                    </div>
                    <p className="text-[10px] text-gray-500 mt-2">Agua que se pierde en la red antes de llegar al usuario.</p>
                  </div>

                  <div>
                    <div className="flex justify-between text-sm mb-2">
                      <span className="text-[#9CA3AF]">Pérdidas Aparentes (Comerciales)</span>
                      <span className="text-white font-medium">{data.perdidas_aparentes_pct}%</span>
                    </div>
                    <div className="h-3 bg-white/5 rounded-full overflow-hidden">
                      <motion.div 
                        initial={{ width: 0 }} animate={{ width: `${data.perdidas_aparentes_pct}%` }} transition={{ duration: 1, delay: 0.4 }}
                        className="h-full bg-[#8B5CF6]" 
                      />
                    </div>
                    <p className="text-[10px] text-gray-500 mt-2">Agua consumida pero no facturada (fraudes, submedición).</p>
                  </div>

                  <div>
                    <div className="flex justify-between text-sm mb-2">
                      <span className="text-[#9CA3AF]">Consumo Autorizado</span>
                      <span className="text-white font-medium">{data.consumo_autorizado_pct}%</span>
                    </div>
                    <div className="h-3 bg-white/5 rounded-full overflow-hidden">
                      <motion.div 
                        initial={{ width: 0 }} animate={{ width: `${data.consumo_autorizado_pct}%` }} transition={{ duration: 1, delay: 0.6 }}
                        className="h-full bg-[#4B5563]" 
                      />
                    </div>
                    <p className="text-[10px] text-gray-500 mt-2">Agua facturada y registrada correctamente.</p>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
