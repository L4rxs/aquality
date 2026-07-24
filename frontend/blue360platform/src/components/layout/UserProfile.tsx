"use client";

import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronUp, ExternalLink, Info, MessageCircle, Power } from "lucide-react";

export default function UserProfile() {
  const [expanded, setExpanded] = useState(false);
  const [devMode, setDevMode] = useState(false);

  return (
    <div className="absolute top-4 right-4 z-50 flex flex-col items-end gap-3 pointer-events-none">
      
      {/* 1. Botón Avatar Circular */}
      <button 
        onClick={() => setExpanded(!expanded)}
        className="pointer-events-auto h-9 w-9 rounded-full flex items-center justify-center bg-[#1A1F35] hover:ring-2 hover:ring-[#06b6d4]/50 transition-all shadow-xl border border-white/10"
      >
        <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-5 h-5 drop-shadow-md">
          <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
          <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
        </svg>
      </button>

      {/* 2. Menú Desplegable Flotante */}
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0, scale: 0.95 }}
            animate={{ height: "auto", opacity: 1, scale: 1 }}
            exit={{ height: 0, opacity: 0, scale: 0.95 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="pointer-events-auto w-60 bg-[#222538] border border-white/5 rounded-xl shadow-2xl overflow-hidden flex flex-col origin-top-right"
          >
            
            {/* Sección 1: Información del Usuario */}
            <div className="flex items-center gap-3 px-4 pt-4 pb-3">
              <div className="h-11 w-11 rounded-full flex-shrink-0 flex items-center justify-center bg-[#1A1F35] shadow-inner border border-white/5">
                <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-6 h-6 drop-shadow-md">
                  <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
                  <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
                </svg>
              </div>
              <div className="flex flex-col">
                <span className="text-[#F9FAFB] text-xs font-bold">Administrador</span>
                <span className="text-[#06B6D4] text-[10px] font-medium truncate w-32">Sesión Activa</span>
                <span className="text-[#F9FAFB] text-[10px] font-semibold mt-0.5">Idioma: Español</span>
              </div>
            </div>

            <div className="mx-5 border-t border-white/5" />

            {/* Sección 2: Configuración Avanzada */}
            <div className="flex flex-col px-4 py-2.5 gap-2.5">
              <div className="flex items-center justify-between cursor-pointer">
                <span className="text-[#F9FAFB] text-xs font-bold">Configuración avanzada</span>
                <ChevronUp className="h-3.5 w-3.5 text-[#8B91A6]" />
              </div>

              {/* Toggle Modo Desarrollo */}
              <div className="flex items-center justify-between">
                <span className="text-[#F9FAFB] text-xs font-medium">Modo desarrollo</span>
                {/* Switch simulado */}
                <button 
                  onClick={() => setDevMode(!devMode)}
                  className={`relative w-8 h-4 rounded-full transition-colors duration-300 ${devMode ? 'bg-[#8B5CF6]' : 'bg-[#4B4E63]/50'}`}
                >
                  <div className={`absolute top-0.5 left-0.5 bg-[#8B91A6] w-3 h-3 rounded-full transition-transform duration-300 ${devMode ? 'translate-x-4 bg-white' : ''}`} />
                </button>
              </div>

              {/* Link Plugins */}
              <a href="#" className="flex items-center gap-1.5 text-[#06B6D4] hover:text-[#22D3EE] hover:underline text-xs font-medium w-fit transition-colors">
                Ver guía de plugins
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>

            <div className="mx-5 border-t border-white/5" />

            {/* Sección 3: Enlaces de Ayuda */}
            <div className="flex flex-col px-4 py-2.5 gap-2.5">
              <a href="#" className="flex items-center gap-2 text-[#8B91A6] hover:text-[#F9FAFB] transition-colors group">
                <Info className="h-3.5 w-3.5" />
                <span className="text-xs font-medium">Explora el <span className="text-[#06B6D4] group-hover:underline group-hover:text-[#22D3EE]">Centro de ayuda</span></span>
              </a>

              <a href="#" className="flex items-center gap-2 text-[#8B91A6] hover:text-[#F9FAFB] transition-colors group">
                <MessageCircle className="h-3.5 w-3.5" />
                <span className="text-xs font-medium">¿Tienes dudas? <span className="text-[#06B6D4] group-hover:underline group-hover:text-[#22D3EE]">Contáctanos</span></span>
              </a>
            </div>

            {/* Sección 4: Cerrar sesión */}
            <button className="flex items-center gap-2 px-4 py-3 mt-0.5 bg-white/5 hover:bg-red-500/10 hover:text-red-400 text-[#F9FAFB] transition-colors border-t border-black/20 w-full text-left">
              <Power className="h-3.5 w-3.5" />
              <span className="text-xs font-bold">Cerrar sesión</span>
            </button>

          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
