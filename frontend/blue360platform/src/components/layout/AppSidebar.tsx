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
  { path: "/anadir-red", name: "Añadir Red", icon: "PlusCircle" as keyof typeof Lucide },
];

export default function AppSidebar() {
  const pathname = usePathname();
  const [expanded, setExpanded] = useState(false); // Guardada por defecto

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const activeItem = navigationItems.find(item => item.path === pathname) || navigationItems[0];

  return (
    <div className="absolute top-4 left-4 z-50 flex flex-col gap-4 pointer-events-none">
      
      {/* 1. Logo Symbol Only */}
      <Link 
        href="/overview"
        className="pointer-events-auto w-12 h-12 mb-2 flex items-center justify-center text-white hover:text-cyan-400 transition-colors cursor-pointer group"
      >
        <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full h-full drop-shadow-md group-hover:drop-shadow-[0_0_25px_rgba(6,182,212,1)] group-hover:brightness-125 transition-all duration-300">
          <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
          <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
        </svg>
      </Link>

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
              
              <Link
                href="/overview"
                className="flex items-center gap-3 px-4 py-2.5 transition-colors group relative text-[#9CA3AF] hover:text-[#06B6D4] hover:bg-white/5 border-b border-white/5 mb-1"
              >
                <div className="h-4 w-4 flex-shrink-0 flex items-center justify-center">
                  <Lucide.ArrowLeft className="h-4 w-4 opacity-70 group-hover:opacity-100 group-hover:-translate-x-1 transition-all" />
                </div>
                <span className="text-sm font-medium">Centro de Operaciones</span>
              </Link>
                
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
