"use client";

import React, { useMemo, useState } from "react";
import { Bell, X, AlertTriangle, MapPin, Clock, Info, Activity, Brain, Network, Droplet } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { Anomalia } from "@/hooks/useAnomalias";
import { useTimeline } from "@/hooks/useTimeline";

interface Props {
  anomalias: Anomalia[];
  isExpanded: boolean;
  onToggleExpand: () => void;
  municipioId?: number;
}

export default function RecentActivityStrip({ anomalias, isExpanded, onToggleExpand, municipioId = 1 }: Props) {
  const [activeTab, setActiveTab] = useState<'alertas' | 'timeline'>('alertas');
  
  // Use real timeline hook
  const { data: timelineData = [] } = useTimeline(municipioId);

  // Groupar alertas
  const alertasResumen = useMemo(() => {
    const conteo: Record<string, { count: number; severidad: string }> = {};
    anomalias.forEach(a => {
      const tipo = a.tipo === "presion_baja" ? "Presión Baja" : 
                   a.tipo === "rotura_probable" ? "Rotura Probable" : 
                   a.tipo === "demanda_anomala" ? "Demanda Anómala" : a.tipo;
      if (!conteo[tipo]) {
        conteo[tipo] = { count: 0, severidad: a.severidad };
      }
      conteo[tipo].count++;
      if (a.severidad === 'critical') conteo[tipo].severidad = 'critical';
      if (a.severidad === 'warning' && conteo[tipo].severidad !== 'critical') conteo[tipo].severidad = 'warning';
    });
    return Object.entries(conteo).map(([tipo, data]) => ({ tipo, ...data }));
  }, [anomalias]);

  const getTimeAgo = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.round(diffMs / 60000);
    if (diffMins < 60) return `hace ${diffMins} min`;
    const diffHours = Math.round(diffMins / 60);
    if (diffHours < 24) return `hace ${diffHours} h`;
    return `hace ${Math.round(diffHours / 24)} d`;
  };

  const getSeveridadColor = (severidad: string) => {
    if (severidad === 'critical') return 'text-red-500 bg-red-500/10 border-red-500/20';
    if (severidad === 'warning') return 'text-amber-500 bg-amber-500/10 border-amber-500/20';
    return 'text-blue-500 bg-blue-500/10 border-blue-500/20';
  };
  
  const getSeveridadBg = (severidad: string) => {
    if (severidad === 'critical') return 'bg-red-500';
    if (severidad === 'warning') return 'bg-amber-500';
    return 'bg-blue-500';
  };

  const getTipoName = (tipo: string) => {
    if (tipo === "presion_baja") return "Presión Baja";
    if (tipo === "rotura_probable") return "Rotura Probable";
    if (tipo === "demanda_anomala") return "Demanda Anómala";
    return tipo;
  };

  const containerVariants = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: { staggerChildren: 0.1 }
    }
  };

  const itemVariants = {
    hidden: { opacity: 0, y: 10 },
    show: { opacity: 1, y: 0 }
  };

  return (
    <>
      <AnimatePresence>
        {!isExpanded ? (
          <motion.div
            layoutId="alert-panel"
            onClick={onToggleExpand}
            className="bg-[#111827]/80 backdrop-blur-md border border-white/5 rounded-xl px-6 py-4 shadow-sm flex items-center gap-6 cursor-pointer hover:border-white/10 transition-colors group relative overflow-hidden shrink-0"
          >
            <div className="absolute inset-0 bg-gradient-to-r from-[#06B6D4]/0 via-[#06B6D4]/5 to-[#06B6D4]/0 opacity-0 group-hover:opacity-100 transition-opacity" />
            <div className="flex items-center gap-3 shrink-0 border-r border-white/5 pr-6">
              <Activity size={16} className="text-[#9CA3AF] group-hover:text-[#06B6D4] transition-colors" />
              <span className="text-[10px] font-bold text-[#9CA3AF] group-hover:text-white uppercase tracking-wider transition-colors">Actividad Reciente</span>
            </div>

            <div className="flex-1 flex items-center gap-6 overflow-hidden">
              <div className="flex items-center gap-2 shrink-0">
                <div className={`w-2 h-2 rounded-full shrink-0 ${alertasResumen.length > 0 ? 'bg-red-500 animate-pulse' : 'bg-green-500'}`}></div>
                <span className="text-sm font-medium text-white">{anomalias.length}</span>
                <span className="text-sm text-[#9CA3AF]">Alertas Activas</span>
              </div>
              <div className="w-px h-4 bg-white/10"></div>
              {timelineData.length > 0 && (
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-sm font-medium text-white">{timelineData[0].mensaje}</span>
                  <span className="text-xs text-[#9CA3AF]">({getTimeAgo(timelineData[0].timestamp)})</span>
                </div>
              )}
            </div>
            
            <div className="shrink-0 text-[#06B6D4] text-[10px] uppercase font-bold tracking-wider opacity-0 group-hover:opacity-100 transition-opacity flex items-center gap-1">
              Click para Expandir
            </div>
          </motion.div>
        ) : (
          <motion.div
            layoutId="alert-panel"
            className="absolute inset-0 z-50 bg-[#0A0E1A]/95 backdrop-blur-xl border border-white/10 rounded-2xl flex flex-col overflow-hidden shadow-2xl"
          >
            {/* Header del panel expandido */}
            <div className="flex items-center justify-between p-6 border-b border-white/5 bg-white/[0.02] shrink-0">
              <div className="flex items-center gap-6">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-[#06B6D4]/10 border border-[#06B6D4]/20 flex items-center justify-center">
                    <Activity size={20} className="text-[#06B6D4]" />
                  </div>
                  <div>
                    <h2 className="text-xl font-bold text-white leading-tight">Registro de Actividad</h2>
                    <p className="text-sm text-[#9CA3AF]">Monitoreo de gemelo digital</p>
                  </div>
                </div>

                {/* TABS */}
                <div className="ml-8 flex p-1 bg-white/5 rounded-lg border border-white/5">
                  <button 
                    onClick={() => setActiveTab('alertas')}
                    className={`relative px-4 py-2 text-sm font-bold uppercase tracking-wider rounded-md transition-colors ${activeTab === 'alertas' ? 'text-white' : 'text-[#9CA3AF] hover:text-white'}`}
                  >
                    {activeTab === 'alertas' && <motion.div layoutId="tab-bg" className="absolute inset-0 bg-[#EF4444]/20 rounded-md" />}
                    <span className="relative z-10 flex items-center gap-2">
                      <Bell size={14} /> Alertas ({anomalias.length})
                    </span>
                  </button>
                  <button 
                    onClick={() => setActiveTab('timeline')}
                    className={`relative px-4 py-2 text-sm font-bold uppercase tracking-wider rounded-md transition-colors ${activeTab === 'timeline' ? 'text-white' : 'text-[#9CA3AF] hover:text-white'}`}
                  >
                    {activeTab === 'timeline' && <motion.div layoutId="tab-bg" className="absolute inset-0 bg-[#06B6D4]/20 rounded-md" />}
                    <span className="relative z-10 flex items-center gap-2">
                      <Clock size={14} /> Timeline IA
                    </span>
                  </button>
                </div>
              </div>

              <button 
                onClick={onToggleExpand}
                className="w-10 h-10 rounded-lg bg-white/5 hover:bg-white/10 border border-white/5 flex items-center justify-center transition-colors group cursor-pointer"
              >
                <X size={20} className="text-[#9CA3AF] group-hover:text-white transition-colors" />
              </button>
            </div>

            {/* Contenido */}
            <div className="flex-1 overflow-auto p-6 relative">
              <AnimatePresence mode="wait">
                {activeTab === 'alertas' && (
                  <motion.div 
                    key="alertas"
                    initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}
                    className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
                  >
                    {anomalias.length > 0 ? (
                      anomalias.map((alerta) => (
                        <div key={alerta.id} className="bg-[#111827]/80 backdrop-blur-md border border-white/10 rounded-xl p-5 hover:border-white/20 transition-all shadow-lg flex flex-col gap-4 relative overflow-hidden group">
                          {/* Glow effect on hover based on severity */}
                          <div className={`absolute -inset-1 opacity-0 group-hover:opacity-20 blur-xl transition-opacity ${getSeveridadBg(alerta.severidad)}`} />
                          
                          {/* Card Header */}
                          <div className="flex items-start justify-between relative z-10">
                            <div className={`px-2.5 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider border flex items-center gap-1.5 ${getSeveridadColor(alerta.severidad)}`}>
                              {alerta.severidad === 'critical' ? <AlertTriangle size={12} /> : alerta.severidad === 'warning' ? <AlertTriangle size={12} /> : <Info size={12} />}
                              {alerta.severidad}
                            </div>
                            <div className="flex items-center gap-1.5 text-xs text-[#9CA3AF] font-medium bg-black/20 px-2 py-1 rounded-md border border-white/5">
                              <Clock size={12} />
                              {getTimeAgo(alerta.creada_en)}
                            </div>
                          </div>

                          {/* Title & Description */}
                          <div className="relative z-10">
                            <h3 className="text-lg font-bold text-white mb-1 flex items-center gap-2">
                              {getTipoName(alerta.tipo)}
                            </h3>
                            <div className="flex items-center gap-1.5 text-xs text-[#06B6D4] font-medium mb-3">
                              <MapPin size={12} />
                              {alerta.nodo_id}
                            </div>
                            <p className="text-sm text-gray-300 leading-relaxed">
                              {alerta.descripcion}
                            </p>
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="col-span-full flex flex-col items-center justify-center py-20 text-[#9CA3AF]">
                        <Bell size={48} className="mb-4 opacity-20" />
                        <p className="text-lg">No hay alertas activas en este momento</p>
                      </div>
                    )}
                  </motion.div>
                )}

                {activeTab === 'timeline' && (
                  <motion.div 
                    key="timeline"
                    initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }}
                    className="max-w-3xl mx-auto py-4"
                  >
                    <motion.div variants={containerVariants} initial="hidden" animate="show" className="relative border-l-2 border-white/10 ml-6 space-y-8 pb-12">
                      <div className="absolute top-0 -left-[5px] w-2 h-2 rounded-full bg-[#06B6D4] animate-ping" />
                      <div className="absolute top-0 -left-[5px] w-2 h-2 rounded-full bg-[#06B6D4]" />
                      
                      {timelineData.map((evento) => (
                        <motion.div variants={itemVariants} key={evento.id} className="relative pl-8 group">
                          {/* Timeline Icon */}
                          <div className={`absolute top-0 -left-4 w-8 h-8 rounded-full border-2 border-[#0A0E1A] flex items-center justify-center
                            ${evento.tipo === 'nhits' ? 'bg-[#8B5CF6] text-white' : 
                              evento.tipo === 'simulacion' ? 'bg-[#06B6D4] text-white' : 
                              evento.tipo === 'stumpy' ? 'bg-[#10B981] text-white' : 'bg-[#F59E0B] text-white'}`}
                          >
                            {evento.tipo === 'nhits' ? <Brain size={14} /> : 
                             evento.tipo === 'simulacion' ? <Network size={14} /> : 
                             evento.tipo === 'stumpy' ? <Activity size={14} /> : <Droplet size={14} />}
                          </div>

                          {/* Event Content */}
                          <div className="bg-white/5 border border-white/5 rounded-xl p-5 hover:bg-white/10 transition-colors">
                            <div className="flex justify-between items-start mb-2">
                              <h4 className="text-lg font-bold text-white">{evento.mensaje}</h4>
                              <span className="text-xs text-[#9CA3AF] bg-black/20 px-2 py-1 rounded flex items-center gap-1">
                                <Clock size={12} /> {getTimeAgo(evento.timestamp)}
                              </span>
                            </div>
                            <div className="flex items-center gap-2 mt-3">
                              <span className="text-xs font-medium uppercase tracking-wider text-[#9CA3AF] bg-white/5 px-2 py-1 rounded">
                                {evento.tipo}
                              </span>
                              {evento.metadata && (
                                <span className="text-sm text-gray-400">
                                  {evento.metadata}
                                </span>
                              )}
                            </div>
                          </div>
                        </motion.div>
                      ))}
                    </motion.div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
