"use client";

import React, { useState } from "react";
import { motion, AnimatePresence, useDragControls } from "framer-motion";
import { X, Minimize2, Maximize2 } from "lucide-react";

type FloatingPanelProps = {
  title: string;
  children: React.ReactNode;
  onClose?: () => void;
  initialPosition?: { x: number; y: number };
  width?: string | number;
  height?: string | number;
  className?: string;
};

// Panel flotante universal con soporte para arrastre (drag), minimizado y cierre (glassmorphism)
export default function FloatingPanel({
  title,
  children,
  onClose,
  initialPosition = { x: 0, y: 0 },
  width = 320,
  height,
  className = "",
}: FloatingPanelProps) {
  const [isMinimized, setIsMinimized] = useState(false);
  const [isVisible, setIsVisible] = useState(true);
  const dragControls = useDragControls();

  const handleClose = () => {
    setIsVisible(false);
    if (onClose) {
      // Disparar onClose tras la animación de salida de exit de Framer Motion
      setTimeout(onClose, 200);
    }
  };

  return (
    <AnimatePresence>
      {isVisible && (
        <motion.div
          drag
          dragControls={dragControls}
          dragListener={false}
          dragMomentum={false}
          dragElastic={0}
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.95 }}
          transition={{ duration: 0.15 }}
          className={`absolute top-0 left-0 z-40 rounded-xl border border-white/10 bg-[#111827]/85 shadow-2xl backdrop-blur-md overflow-hidden flex flex-col ${className}`}
          style={{ width, height: isMinimized ? "auto" : height, x: initialPosition.x, y: initialPosition.y }}
        >
          {/* Cabecera del Panel (Control de Arrastre mediante PointerDown) */}
          <div 
            onPointerDown={(event) => dragControls.start(event)}
            className="flex items-center justify-between px-4 py-2.5 bg-[#0A0E1A]/60 border-b border-white/5 cursor-move select-none"
          >
            <span className="text-[10px] font-bold text-[#F9FAFB] tracking-wider uppercase truncate max-w-[80%]">
              {title}
            </span>
            <div className="flex items-center gap-1.5">
              {/* Minimizar */}
              <button
                type="button"
                onClick={() => setIsMinimized(!isMinimized)}
                className="p-1 rounded hover:bg-white/5 text-[#9CA3AF] hover:text-[#F9FAFB] transition-colors"
                title={isMinimized ? "Maximizar" : "Minimizar"}
              >
                {isMinimized ? <Maximize2 className="h-3.5 w-3.5" /> : <Minimize2 className="h-3.5 w-3.5" />}
              </button>
              {/* Cerrar */}
              {onClose && (
                <button
                  onClick={handleClose}
                  className="p-1 rounded hover:bg-white/5 text-[#9CA3AF] hover:text-[#EF4444] transition-colors"
                  title="Cerrar"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Contenedor del Cuerpo */}
          <motion.div
            animate={{ height: isMinimized ? 0 : "auto", opacity: isMinimized ? 0 : 1 }}
            transition={{ duration: 0.2 }}
            className="flex-1 overflow-hidden flex flex-col"
          >
            {!isMinimized && (
              <div 
                className="p-4 overflow-y-auto flex-1"
                style={{ maxHeight: height ? "calc(100% - 10px)" : "350px" }}
              >
                {children}
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
