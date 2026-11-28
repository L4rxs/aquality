import React from 'react';
import { motion } from 'framer-motion';
import { NetworkMapAnim } from '../ui/NetworkMapAnim';

export const HeroSection: React.FC = () => {
  return (
    <section className="relative w-full h-screen overflow-hidden bg-brand-black flex flex-col justify-center">
      {/* Background Anim */}
      <div className="absolute inset-0 z-0 opacity-40 mix-blend-screen">
        <NetworkMapAnim />
      </div>
      
      {/* Overlay Gradient */}
      <div className="absolute inset-0 z-10 bg-gradient-to-t from-brand-black via-brand-black/80 to-transparent"></div>

      {/* Content */}
      <motion.div 
        initial={{ opacity: 0, y: 30 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, ease: "easeOut" }}
        className="relative z-20 max-w-5xl mx-auto px-6 text-center mt-16"
      >
        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-brand-cyan/30 bg-brand-cyan/10 text-brand-cyan text-xs font-bold tracking-wider uppercase mb-8 shadow-[0_0_15px_rgba(0,194,255,0.2)]">
          <div className="w-2 h-2 rounded-full bg-brand-cyan animate-pulse"></div>
          Agente de IA para Redes de Acueducto
        </div>
        
        <h1 className="font-sora text-5xl md:text-7xl font-extrabold tracking-tight mb-6 leading-tight">
          <span className="text-white">La plataforma de IA para la </span>
          <br className="hidden md:block"/>
          <span className="bg-gradient-to-r from-white to-brand-cyan text-transparent bg-clip-text">gestión del agua</span>
        </h1>
        
        <p className="text-lg md:text-xl text-gray-300 max-w-3xl mx-auto mb-10 leading-relaxed">
          Creada para el agua. Potenciada por IA. Visualiza tu red, simula decisiones y anticipa fallas antes de que ocurran. Sin sensores, sin SCADA.
        </p>
        
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <a href="#contacto" className="w-full sm:w-auto px-8 py-3.5 bg-brand-blue hover:bg-blue-600 text-white font-bold rounded-lg transition-all shadow-[0_0_20px_rgba(30,111,255,0.4)] hover:shadow-[0_0_30px_rgba(30,111,255,0.6)]">
            Solicitar acceso
          </a>
          <a href="https://qatium.app" target="_blank" rel="noopener noreferrer" className="w-full sm:w-auto px-8 py-3.5 bg-white/5 hover:bg-white/10 border border-white/10 text-white font-bold rounded-lg transition-all backdrop-blur-sm">
            Ver Demo
          </a>
        </div>
      </motion.div>
    </section>
  );
};
