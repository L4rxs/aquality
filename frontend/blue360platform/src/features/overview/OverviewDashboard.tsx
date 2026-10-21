"use client";

import React, { useState, useMemo } from "react";
import { AnimatePresence, motion } from "framer-motion";
import OverviewHeader from "./OverviewHeader";
import HeroKpiStrip from "./components/HeroKpiStrip";
import WaterBalancePanel from "./panels/WaterBalancePanel";
import SystemStatusPanel from "./panels/SystemStatusPanel";
import RecentActivityStrip from "./panels/RecentActivityStrip";
import { useOverviewDashboard } from "@/hooks/useOverviewDashboard";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useMapStore } from "@/store/mapStore";

export default function OverviewDashboard() {
  const selectedNetworkId = useMapStore((state) => state.selectedNetworkId) ?? 1;
  const setNetworkId = useMapStore((state) => state.setNetworkId);
  const [isAlertPanelExpanded, setIsAlertPanelExpanded] = useState(false);
  const { data, isLoading } = useOverviewDashboard(selectedNetworkId);
  const { data: anomalias } = useAnomalias(selectedNetworkId);

  const combinedData = useMemo(() => {
    if (!data) return null;
    if (!anomalias) return data;

    const tipoMap: Record<string, string> = {
      presion_baja: "Presión Baja",
      rotura_probable: "Rotura Probable",
      demanda_anomala: "Demanda Anómala",
    };

    const recientes = anomalias.map((a) => ({
      id: a.id,
      tipo: tipoMap[a.tipo] || a.tipo,
      severidad: a.severidad,
      descripcion: `[${a.nodo_id}] ${a.descripcion}`,
    }));

    return {
      ...data,
      alertas: {
        ...data.alertas,
        activas: anomalias.length,
        recientes,
      },
    };
  }, [data, anomalias]);

  return (
    <div className="h-screen w-full bg-[#0A0E1A] flex flex-col text-white overflow-hidden">
      <OverviewHeader 
        selectedNetworkId={selectedNetworkId} 
        onNetworkChange={setNetworkId}
        isUpdating={isLoading}
        hasError={!isLoading && !combinedData}
      />
      
      {isLoading || !combinedData ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="w-8 h-8 border-4 border-[#06B6D4] border-t-transparent rounded-full animate-spin"></div>
        </div>
      ) : (
        <div className="flex-1 overflow-hidden p-6 relative">
          <div className="max-w-[1400px] mx-auto h-full flex flex-col gap-6 relative">
            
            <div className="flex flex-col gap-6 flex-1 min-h-[500px]">
              <AnimatePresence mode="wait">
                {!isAlertPanelExpanded && (
                  <motion.div
                    key="main-dashboard-panels"
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.95 }}
                    transition={{ duration: 0.3 }}
                    className="flex flex-col gap-6 flex-1"
                  >
                    {/* TOP: Hero Strip */}
                    {combinedData.sin_datos && (
                      <div className="px-4 py-2 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs font-medium">
                        Sin datos suficientes para esta red — importa resultados o ejecuta una simulación para poblar el tablero.
                      </div>
                    )}
                    <HeroKpiStrip data={combinedData} />

                    {/* MIDDLE: 60/40 Split */}
                    <div className="flex flex-col lg:flex-row gap-6 flex-1">
                      <div className="w-full lg:w-3/5 flex flex-col">
                        <WaterBalancePanel data={combinedData.balance} />
                      </div>
                      <div className="w-full lg:w-2/5 flex flex-col">
                        <SystemStatusPanel data={combinedData} />
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* BOTTOM: Recent Activity */}
              <RecentActivityStrip 
                anomalias={anomalias || []} 
                isExpanded={isAlertPanelExpanded}
                onToggleExpand={() => setIsAlertPanelExpanded(!isAlertPanelExpanded)}
                municipioId={selectedNetworkId}
              />
            </div>

          </div>
        </div>
      )}
    </div>
  );
}

