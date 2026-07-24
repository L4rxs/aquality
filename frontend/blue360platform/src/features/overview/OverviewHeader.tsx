"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useMapStore } from "@/store/mapStore";
import { ChevronDown, ArrowRight, User, RefreshCw, CheckCircle2, XCircle, PlusCircle } from "lucide-react";

// Mock de municipios disponibles (idealmente viene de un endpoint, pero para esta iteración lo hardcodeamos)
const MUNICIPIOS = [
  { id: 1, nombre: "Cereté" },
  { id: 2, nombre: "Ciénaga de Oro" },
  { id: 3, nombre: "Sahagún" },
  { id: 4, nombre: "San Carlos" },
];

interface OverviewHeaderProps {
  selectedNetworkId: number | null;
  onNetworkChange: (id: number) => void;
  isUpdating?: boolean;
  hasError?: boolean;
}

export default function OverviewHeader({ selectedNetworkId, onNetworkChange, isUpdating, hasError }: OverviewHeaderProps) {
  const router = useRouter();
  const setNetworkId = useMapStore((state) => state.setNetworkId);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);

  const selectedMunicipio = MUNICIPIOS.find(m => m.id === selectedNetworkId) || MUNICIPIOS[0];

  const handleOpenMap = () => {
    // 1. Guardar la red en el store persistente
    setNetworkId(selectedMunicipio.id);
    // 2. Navegar a la plataforma
    router.push("/mapa");
  };

  return (
    <header className="flex justify-between items-center px-8 py-4 bg-[#0A0E1A] border-b border-white/5">
      
      {/* Left: Logo & Selector */}
      <div className="flex items-center gap-8">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 flex items-center justify-center">
            <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full h-full">
              <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
              <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
            </svg>
          </div>
          <div className="flex flex-col ml-1">
            <span 
              className="text-white font-bold tracking-[0.1em] text-lg leading-none"
              style={{ textShadow: "-1px 0px 0px rgba(0, 194, 255, 0.7), 1px 0px 0px rgba(255, 50, 0, 0.7)" }}
            >
              AQUALITY
            </span>
            <span className="text-[#06B6D4] font-semibold tracking-[0.25em] text-[9px] leading-tight mt-0.5 uppercase">
              Platform
            </span>
          </div>
        </div>
        
        <div className="h-8 w-px bg-white/10"></div>
        
        {/* Network Selector Dropdown */}
        <div className="relative">
          <button 
            onClick={() => setIsDropdownOpen(!isDropdownOpen)}
            className="group flex items-center gap-3 bg-white/[0.02] hover:bg-white/[0.05] border border-white/5 hover:border-white/10 transition-all px-4 py-1.5 rounded-lg"
          >
            <div className="flex flex-col items-start">
              <span className="text-[9px] text-[#9CA3AF] uppercase tracking-wider font-semibold">Red Activa</span>
              <span className="font-medium text-sm text-white group-hover:text-[#06B6D4] transition-colors">{selectedMunicipio.nombre}</span>
            </div>
            <div className="w-6 h-6 rounded bg-black/20 flex items-center justify-center ml-2 border border-white/5">
              <ChevronDown size={14} className={`text-[#9CA3AF] transition-transform ${isDropdownOpen ? 'rotate-180' : ''}`} />
            </div>
          </button>
          
          {isDropdownOpen && (
            <div className="absolute top-full left-0 mt-2 w-56 bg-[#111827]/95 backdrop-blur-xl border border-white/10 rounded-lg shadow-2xl z-50 overflow-hidden">
              <div className="px-3 py-2 border-b border-white/5 bg-white/5">
                <span className="text-[10px] text-[#9CA3AF] uppercase tracking-wider font-semibold">Municipios Disponibles</span>
              </div>
              <div className="p-1">
                {MUNICIPIOS.map((m) => (
                  <button
                    key={m.id}
                    onClick={() => {
                      onNetworkChange(m.id);
                      setIsDropdownOpen(false);
                    }}
                    className={`w-full text-left px-3 py-2 text-sm rounded-md transition-colors flex items-center justify-between ${
                      m.id === selectedMunicipio.id 
                        ? 'bg-[#06B6D4]/10 text-[#06B6D4] font-medium' 
                        : 'text-gray-300 hover:bg-white/5 hover:text-white'
                    }`}
                  >
                    {m.nombre}
                    {m.id === selectedMunicipio.id && (
                      <div className="w-1.5 h-1.5 rounded-full bg-[#06B6D4]"></div>
                    )}
                  </button>
                ))}
                
                <div className="h-px bg-white/5 my-1 mx-2" />
                <button
                  onClick={() => {
                    setIsDropdownOpen(false);
                    router.push("/anadir-red");
                  }}
                  className="w-full text-left px-3 py-2 text-sm rounded-md transition-colors flex items-center gap-2 text-[#06B6D4] hover:bg-[#06B6D4]/10 font-medium mt-1"
                >
                  <PlusCircle className="h-4 w-4" />
                  Añadir nueva red...
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right: Actions & User */}
      <div className="flex items-center gap-6">
        <button 
          onClick={handleOpenMap}
          className="group flex items-center gap-2 bg-[#06B6D4] hover:bg-[#0891B2] text-white px-5 py-2 rounded-lg font-medium transition-all shadow-[0_0_15px_rgba(6,182,212,0.3)] hover:shadow-[0_0_20px_rgba(6,182,212,0.5)] text-sm"
        >
          <span>Abrir Mapa</span>
          <ArrowRight size={16} className="group-hover:translate-x-1 transition-transform" />
        </button>
        
        <div className="h-6 w-px bg-white/10"></div>
        
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/5 border border-white/5">
          {isUpdating ? (
            <>
              <RefreshCw size={14} className="text-[#06B6D4] animate-spin" />
              <span className="text-[10px] text-[#9CA3AF] font-medium tracking-wide uppercase">Actualizando</span>
            </>
          ) : hasError ? (
            <>
              <XCircle size={14} className="text-[#EF4444]" />
              <span className="text-[10px] text-[#EF4444] font-medium tracking-wide uppercase">Error de Conexión</span>
            </>
          ) : (
            <>
              <CheckCircle2 size={14} className="text-[#10B981]" />
              <span className="text-[10px] text-[#10B981] font-medium tracking-wide uppercase">Sistema en Línea</span>
            </>
          )}
        </div>

        <div className="h-6 w-px bg-white/10"></div>
        
        <div className="w-9 h-9 rounded-full bg-[#1E293B] flex items-center justify-center border border-white/10 text-gray-400 hover:text-white cursor-pointer transition-colors hover:border-[#06B6D4]">
          <User size={16} />
        </div>
      </div>
      
    </header>
  );
}
