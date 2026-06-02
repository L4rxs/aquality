"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import * as Lucide from "lucide-react";

const navigationItems = [
  { path: "/mapa", name: "Mapa Hidráulico", icon: "Map" as keyof typeof Lucide },
  { path: "/stumpy", name: "Anomalías (STUMPY)", icon: "Zap" as keyof typeof Lucide },
  { path: "/nhits", name: "Predicción (N-HiTS)", icon: "TrendingUp" as keyof typeof Lucide },
  { path: "/escenarios", name: "Escenarios What-If", icon: "GitBranch" as keyof typeof Lucide },
  { path: "/watermain", name: "Watermain Shutdown", icon: "Scissors" as keyof typeof Lucide },
  { path: "/telecontrol", name: "Telecontrol Virtual", icon: "Sliders" as keyof typeof Lucide },
  { path: "/balance", name: "Balance Hídrico", icon: "Activity" as keyof typeof Lucide },
  { path: "/calidad", name: "Calidad del Agua", icon: "Droplet" as keyof typeof Lucide },
  { path: "/reportes", name: "Reportes SSPD", icon: "ClipboardList" as keyof typeof Lucide },
];

export default function AppSidebar() {
  const pathname = usePathname();
  const [expanded, setExpanded] = useState(true); // Abierto por defecto

  const activeItem = navigationItems.find(item => item.path === pathname) || navigationItems[0];

  return (
    <div className="absolute top-4 left-4 z-50 flex flex-col gap-4 pointer-events-none">
      
      {/* 1. Cápsula del Logo (Independiente) */}
      <div className="pointer-events-auto flex items-center gap-3 bg-[#111827]/85 backdrop-blur-md px-3 py-2.5 rounded-lg border border-white/10 shadow-xl w-max">
        <div className="h-6 w-6 flex-shrink-0 flex items-center justify-center rounded-md bg-gradient-to-tr from-[#06B6D4] to-[#8B5CF6] text-white text-[10px] font-black tracking-tighter shadow-lg">
          B3
        </div>
        <span className="text-xs font-bold tracking-widest text-[#F9FAFB] uppercase pr-2">
          Blue360 Platform
        </span>
      </div>

      {/* 2. Botón Toggle Independiente */}
      <button 
        onClick={() => setExpanded(!expanded)} 
        className="pointer-events-auto flex items-center justify-between px-3 py-2 bg-transparent hover:bg-white/5 transition-colors border border-white/30 rounded-lg w-[210px]"
      >
        <div className="flex items-center gap-2 text-sm font-bold text-[#F9FAFB]">
          <Lucide.LayoutGrid className="h-4 w-4" />
          <span>Operaciones</span>
        </div>
        <Lucide.ChevronUp 
          className={`h-4 w-4 text-[#9CA3AF] transition-transform duration-300 ${expanded ? "" : "rotate-180"}`} 
        />
      </button>

      {/* 3. Menú Desplegable Flotante */}
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: "easeInOut" }}
            className="pointer-events-auto w-[210px] bg-[#222538]/95 backdrop-blur-md rounded-lg shadow-2xl overflow-hidden flex flex-col"
          >
            <div className="flex flex-col py-2">
              <div className="px-4 py-2 text-[10px] font-bold text-[#8B5CF6] uppercase tracking-wider">
                Modos de Trabajo
              </div>
                
                {navigationItems.map((item) => {
                  const IconComponent = Lucide[item.icon] as React.ComponentType<{ className?: string }>;
                  const isActive = pathname === item.path || (pathname === "/" && item.path === "/mapa");

                  return (
                    <Link
                      key={item.path}
                      href={item.path}
                      className={`flex items-center gap-3 px-4 py-2.5 transition-colors group relative ${
                        isActive
                          ? "bg-[#06B6D4]/10 text-[#F9FAFB]"
                          : "text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/5"
                      }`}
                    >
                      {/* Indicador activo lateral */}
                      {isActive && (
                        <div className="absolute left-0 top-0 bottom-0 w-0.5 bg-[#06B6D4]" />
                      )}

                      {/* Icono */}
                      <div className="h-4 w-4 flex-shrink-0 flex items-center justify-center">
                        {IconComponent && (
                          <IconComponent 
                            className={`h-4 w-4 ${isActive ? "text-[#06B6D4]" : "text-[#9CA3AF] group-hover:text-[#F9FAFB]"}`} 
                          />
                        )}
                      </div>

                      {/* Texto */}
                      <span className={`text-xs font-semibold tracking-wide ${isActive ? "font-bold" : ""}`}>
                        {item.name}
                      </span>
                    </Link>
                  );
                })}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
    </div>
  );
}
