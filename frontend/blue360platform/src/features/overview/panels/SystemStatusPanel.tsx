"use client";

import React, { useState, useEffect } from "react";
import { OverviewData } from "@/hooks/useOverviewDashboard";
import { X, Network, Brain, Play, Sparkles } from "lucide-react";
import { motion, AnimatePresence, useMotionValue, useTransform, animate } from "framer-motion";
import { useRouter } from "next/navigation";

const AnimatedCounter = ({ value }: { value: number }) => {
  const count = useMotionValue(0);
  const rounded = useTransform(count, (latest) => Math.round(latest));
  useEffect(() => {
    const controls = animate(count, value, { duration: 1.5, ease: "easeOut" });
    return controls.stop;
  }, [value, count]);
  return <motion.span>{rounded}</motion.span>;
};

export default function SystemStatusPanel({ data }: { data: OverviewData }) {
  const [expandedCard, setExpandedCard] = useState<'model' | 'ia' | null>(null);
  const router = useRouter();

  const formatDate = (isoString: string | null) => {
    if (!isoString) return "No hay datos";
    return new Date(isoString).toLocaleDateString('es-ES', { 
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'
    });
  };

  return (
    <>
      {/* Container Normal (Flex column) */}
      <div className="flex flex-col gap-6 h-full">
        
        {/* Model Card */}
        <AnimatePresence>
          {expandedCard !== 'model' && (
            <motion.div 
              layoutId="model-card"
              onClick={() => setExpandedCard('model')}
              className={`bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-6 flex-1 shadow-sm cursor-pointer group relative overflow-hidden ${expandedCard === 'ia' ? 'hidden' : 'flex flex-col'}`}
              whileHover={{ scale: 1.02, boxShadow: "0 0 30px rgba(6,182,212,0.15)" }}
            >
              <div className="absolute inset-0 bg-gradient-to-br from-[#06B6D4]/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
              
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider flex items-center gap-2">
                  <Network size={14} className="text-[#06B6D4]" />
                  Modelo EPANET
                </h3>
                <motion.div 
                  initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 300 }}
                  className={`px-2 py-0.5 rounded text-[9px] font-bold ${data.modelo_epanet.calibrado ? 'bg-[#10B981]/10 text-[#10B981]' : 'bg-[#F59E0B]/10 text-[#F59E0B]'}`}
                >
                  {data.modelo_epanet.calibrado ? 'Calibrado' : 'Sin Calibrar'}
                </motion.div>
              </div>
              
              <div className="flex items-baseline gap-2 mb-1">
                <span className="text-xl font-medium text-white">{data.modelo_epanet.version}</span>
              </div>
              
              <div className="grid grid-cols-2 gap-y-3 gap-x-4 mt-4">
                <div>
                  <div className="text-lg font-light text-white"><AnimatedCounter value={data.modelo_epanet.nodos} /></div>
                  <div className="flex items-center gap-1 text-[10px] text-[#9CA3AF] uppercase"><div className="w-1.5 h-1.5 rounded-full bg-[#06B6D4]"></div>Nodos</div>
                </div>
                <div>
                  <div className="text-lg font-light text-white"><AnimatedCounter value={data.modelo_epanet.tuberias} /></div>
                  <div className="flex items-center gap-1 text-[10px] text-[#9CA3AF] uppercase"><div className="w-1.5 h-1.5 rounded-full bg-[#8B5CF6]"></div>Tuberías</div>
                </div>
                <div className="col-span-2 mt-2 pt-2 border-t border-white/5">
                  <div className="text-sm font-medium text-white">{data.modelo_epanet.presion_media_mca.toFixed(1)} mca</div>
                  <div className="text-[10px] text-[#9CA3AF]">Presión media (Rango: {data.modelo_epanet.rango_presion.min} - {data.modelo_epanet.rango_presion.max})</div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* IA Card */}
        <AnimatePresence>
          {expandedCard !== 'ia' && (
            <motion.div 
              layoutId="ia-card"
              onClick={() => setExpandedCard('ia')}
              className={`bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl p-6 flex-1 shadow-sm flex flex-col justify-between cursor-pointer group relative overflow-hidden ${expandedCard === 'model' ? 'hidden' : ''}`}
              whileHover={{ scale: 1.02, boxShadow: "0 0 30px rgba(139,92,246,0.15)" }}
            >
              <div className="absolute inset-0 bg-gradient-to-br from-[#8B5CF6]/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />

              <div className="flex items-center justify-between mb-4">
                <h3 className="text-[10px] font-bold text-[#9CA3AF] uppercase tracking-wider flex items-center gap-2">
                  <Brain size={14} className="text-[#8B5CF6]" />
                  Motor de IA
                </h3>
              </div>
              
              <div className="space-y-4 relative z-10">
                <div className="flex justify-between items-center pb-3 border-b border-white/5">
                  <div className="flex flex-col">
                    <span className="text-sm font-medium text-white">{data.ia.nhits_version}</span>
                    <span className="text-[9px] text-[#9CA3AF]">Última predicción: {formatDate(data.ia.ultima_prediccion)}</span>
                  </div>
                  <div className="text-right">
                    <span className="text-sm text-[#10B981] font-medium flex items-center gap-1 justify-end">
                      <motion.div animate={{ scale: [1, 1.3, 1] }} transition={{ repeat: Infinity, duration: 2 }} className="w-1.5 h-1.5 rounded-full bg-[#10B981]" />
                      MAPE: {data.ia.nhits_mape_7d}%
                    </span>
                  </div>
                </div>
                
                <div className="flex flex-col gap-1 pb-3">
                  <span className="text-xs font-medium text-white flex items-center gap-1.5">
                    <Sparkles size={12} className="text-[#06B6D4]" /> STUMPY Anomaly
                  </span>
                  <div className="flex items-center gap-3">
                    <span className="text-[10px] text-[#9CA3AF]">{data.ia.stumpy_anomalias_7d} anomalías (7d)</span>
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] px-1 bg-red-500/10 text-red-500 rounded">{data.ia.stumpy_breakdown.critical} critical</span>
                      <span className="text-[10px] px-1 bg-amber-500/10 text-amber-500 rounded">{data.ia.stumpy_breakdown.warning} warning</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center gap-2 mt-4 relative z-10">
                <motion.button 
                  whileHover={{ scale: 1.05, boxShadow: "0 0 15px rgba(6,182,212,0.3)" }}
                  whileTap={{ scale: 0.95 }}
                  onClick={(e) => { e.stopPropagation(); router.push('/escenarios'); }}
                  className="flex-1 bg-white/5 hover:bg-white/10 text-white text-[10px] font-medium uppercase tracking-wider py-2 rounded-lg border border-white/5 transition-colors flex items-center justify-center gap-1.5 group/btn"
                >
                  <Play size={10} className="text-[#06B6D4] group-hover/btn:translate-x-0.5 transition-transform" />
                  Simular
                </motion.button>
                <motion.button 
                  whileHover={{ scale: 1.05, boxShadow: "0 0 15px rgba(139,92,246,0.3)" }}
                  whileTap={{ scale: 0.95 }}
                  onClick={(e) => { e.stopPropagation(); router.push('/nhits'); }}
                  className="flex-1 bg-[#8B5CF6]/10 hover:bg-[#8B5CF6]/20 text-[#8B5CF6] text-[10px] font-bold uppercase tracking-wider py-2 rounded-lg border border-[#8B5CF6]/20 transition-colors flex items-center justify-center gap-1.5 group/btn"
                >
                  <Brain size={10} className="group-hover/btn:scale-110 transition-transform" />
                  N-HiTS
                </motion.button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* EXPANDED OVERLAYS */}
      <AnimatePresence>
        {expandedCard === 'model' && (
          <motion.div 
            layoutId="model-card"
            className="absolute inset-4 z-50 bg-[#0A0E1A]/95 backdrop-blur-xl border border-white/10 rounded-2xl flex flex-col overflow-hidden shadow-2xl p-8"
          >
            <div className="flex justify-between items-start mb-8">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-xl bg-[#06B6D4]/10 border border-[#06B6D4]/20 flex items-center justify-center">
                  <Network size={24} className="text-[#06B6D4]" />
                </div>
                <div>
                  <h2 className="text-2xl font-bold text-white">Modelo EPANET</h2>
                  <p className="text-[#9CA3AF]">Red Hidráulica: {data.modelo_epanet.version}</p>
                </div>
              </div>
              <button onClick={() => setExpandedCard(null)} className="w-10 h-10 rounded-lg bg-white/5 flex items-center justify-center hover:bg-white/10 transition-colors">
                <X size={20} className="text-[#9CA3AF]" />
              </button>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
              <div className="bg-white/5 p-4 rounded-xl border border-white/5">
                <div className="text-[10px] text-[#9CA3AF] uppercase mb-1">Nodos</div>
                <div className="text-2xl font-light text-white">{data.modelo_epanet.nodos}</div>
              </div>
              <div className="bg-white/5 p-4 rounded-xl border border-white/5">
                <div className="text-[10px] text-[#9CA3AF] uppercase mb-1">Tuberías</div>
                <div className="text-2xl font-light text-white">{data.modelo_epanet.tuberias}</div>
              </div>
              <div className="bg-white/5 p-4 rounded-xl border border-white/5">
                <div className="text-[10px] text-[#9CA3AF] uppercase mb-1">Tanques</div>
                <div className="text-2xl font-light text-white">{data.modelo_epanet.tanques}</div>
              </div>
              <div className="bg-white/5 p-4 rounded-xl border border-white/5">
                <div className="text-[10px] text-[#9CA3AF] uppercase mb-1">Bombas</div>
                <div className="text-2xl font-light text-white">{data.modelo_epanet.bombas}</div>
              </div>
            </div>

            <div className="flex-1 bg-white/[0.02] rounded-xl border border-white/5 p-6 flex flex-col justify-center">
              <div className="text-center">
                <div className="text-[10px] text-[#9CA3AF] uppercase tracking-wider mb-2">Presión Media de la Red</div>
                <div className="text-5xl font-light text-white mb-2">{data.modelo_epanet.presion_media_mca.toFixed(1)} <span className="text-xl text-[#06B6D4]">mca</span></div>
                <div className="text-sm text-gray-500">Rango Operativo: {data.modelo_epanet.rango_presion.min} a {data.modelo_epanet.rango_presion.max} mca</div>
              </div>
            </div>

            <div className="mt-8 flex justify-between text-xs text-gray-500">
              <span>Última carga INP: {formatDate(data.modelo_epanet.ultima_carga_inp)}</span>
              <span className="flex items-center gap-1.5">
                Estado: {data.modelo_epanet.calibrado ? <span className="text-[#10B981]">Calibrado</span> : <span className="text-[#F59E0B]">Sin Calibrar</span>}
              </span>
            </div>
          </motion.div>
        )}

        {expandedCard === 'ia' && (
          <motion.div 
            layoutId="ia-card"
            className="absolute inset-4 z-50 bg-[#0A0E1A]/95 backdrop-blur-xl border border-white/10 rounded-2xl flex flex-col overflow-hidden shadow-2xl p-8"
          >
            <div className="flex justify-between items-start mb-8">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-xl bg-[#8B5CF6]/10 border border-[#8B5CF6]/20 flex items-center justify-center">
                  <Brain size={24} className="text-[#8B5CF6]" />
                </div>
                <div>
                  <h2 className="text-2xl font-bold text-white">Motor de Inteligencia Artificial</h2>
                  <p className="text-[#9CA3AF]">Modelos Predictivos y Detección de Anomalías</p>
                </div>
              </div>
              <button onClick={() => setExpandedCard(null)} className="w-10 h-10 rounded-lg bg-white/5 flex items-center justify-center hover:bg-white/10 transition-colors">
                <X size={20} className="text-[#9CA3AF]" />
              </button>
            </div>

            <div className="flex flex-col gap-6 flex-1">
              <div className="bg-gradient-to-r from-white/5 to-transparent p-6 rounded-xl border border-white/5 flex items-center justify-between">
                <div>
                  <h4 className="text-lg font-bold text-white mb-1">{data.ia.nhits_version}</h4>
                  <p className="text-sm text-gray-400">Modelo de predicción de demanda multi-tasa 24h</p>
                </div>
                <div className="text-right">
                  <div className="text-[10px] text-[#9CA3AF] uppercase mb-1">Precisión (MAPE 7d)</div>
                  <div className="text-3xl font-light text-[#10B981]">{data.ia.nhits_mape_7d}%</div>
                </div>
              </div>

              <div className="bg-gradient-to-r from-white/5 to-transparent p-6 rounded-xl border border-white/5">
                <div className="flex justify-between items-center mb-4">
                  <h4 className="text-lg font-bold text-white flex items-center gap-2"><Sparkles size={18} className="text-[#06B6D4]" /> STUMPY Anomaly</h4>
                  <span className="text-sm text-gray-400">{data.ia.stumpy_anomalias_7d} anomalías en los últimos 7 días</span>
                </div>
                <div className="flex gap-4">
                  <div className="flex-1 bg-red-500/10 border border-red-500/20 rounded-lg p-4 text-center">
                    <div className="text-2xl font-bold text-red-500">{data.ia.stumpy_breakdown.critical}</div>
                    <div className="text-[10px] uppercase text-red-500/80">Críticas</div>
                  </div>
                  <div className="flex-1 bg-amber-500/10 border border-amber-500/20 rounded-lg p-4 text-center">
                    <div className="text-2xl font-bold text-amber-500">{data.ia.stumpy_breakdown.warning}</div>
                    <div className="text-[10px] uppercase text-amber-500/80">Advertencias</div>
                  </div>
                  <div className="flex-1 bg-blue-500/10 border border-blue-500/20 rounded-lg p-4 text-center">
                    <div className="text-2xl font-bold text-blue-500">{data.ia.stumpy_breakdown.info}</div>
                    <div className="text-[10px] uppercase text-blue-500/80">Informativas</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-8 flex gap-4">
              <motion.button 
                whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.98 }}
                onClick={() => router.push('/escenarios')}
                className="flex-1 bg-[#06B6D4] hover:bg-[#0891B2] text-white font-medium py-3 rounded-xl transition-colors flex items-center justify-center gap-2"
              >
                <Play size={16} /> Ejecutar Simulación
              </motion.button>
              <motion.button 
                whileHover={{ scale: 1.02 }} whileTap={{ scale: 0.98 }}
                onClick={() => router.push('/nhits')}
                className="flex-1 bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-medium py-3 rounded-xl transition-colors flex items-center justify-center gap-2"
              >
                <Brain size={16} /> Lanzar Predicción N-HiTS
              </motion.button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
