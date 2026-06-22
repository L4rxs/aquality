"use client";

import React, { useState } from "react";
import OverviewHeader from "./OverviewHeader";
import HeroKpiStrip from "./components/HeroKpiStrip";
import WaterBalancePanel from "./panels/WaterBalancePanel";
import SystemStatusPanel from "./panels/SystemStatusPanel";
import RecentActivityStrip from "./panels/RecentActivityStrip";
import { useOverviewDashboard } from "@/hooks/useOverviewDashboard";

export default function OverviewDashboard() {
  const [selectedNetworkId, setSelectedNetworkId] = useState<number>(1);
  const { data, isLoading } = useOverviewDashboard(selectedNetworkId);

  return (
    <div className="h-screen w-full bg-[#0A0E1A] flex flex-col text-white overflow-hidden">
      <OverviewHeader 
        selectedNetworkId={selectedNetworkId} 
        onNetworkChange={setSelectedNetworkId} 
        isUpdating={isLoading}
        hasError={!isLoading && !data}
      />
      
      {isLoading || !data ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="w-8 h-8 border-4 border-[#06B6D4] border-t-transparent rounded-full animate-spin"></div>
        </div>
      ) : (
        <div className="flex-1 overflow-auto p-6">
          <div className="max-w-[1400px] mx-auto h-full flex flex-col gap-6">
            
            <div className="flex justify-between items-end mb-4">
              <h2 className="text-2xl font-light tracking-tight text-white">Resumen Operativo</h2>
            </div>

            <div className="flex flex-col gap-6 flex-1 min-h-[500px]">
              {/* TOP: Hero Strip */}
              <HeroKpiStrip data={data} />

              {/* MIDDLE: 60/40 Split */}
              <div className="flex flex-col lg:flex-row gap-6 flex-1">
                <div className="w-full lg:w-3/5 flex flex-col">
                  <WaterBalancePanel data={data.balance} />
                </div>
                <div className="w-full lg:w-2/5 flex flex-col">
                  <SystemStatusPanel data={data} />
                </div>
              </div>

              {/* BOTTOM: Recent Activity */}
              <RecentActivityStrip data={data.alertas} />
            </div>

          </div>
        </div>
      )}
    </div>
  );
}
