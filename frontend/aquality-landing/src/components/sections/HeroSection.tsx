import React from 'react';
import { motion } from 'framer-motion';
import { NetworkMapAnim } from '../ui/NetworkMapAnim';
import { CONTACT_EMAIL } from '../../contact';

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
          Gemelo digital para redes de acueducto
        </div>
        
        <h1 className="font-sora text-5xl md:text-7xl font-extrabold tracking-tight mb-6 leading-tight">
          <span className="text-white">Simula tu red de acueducto </span>
          <br className="hidden md:block"/>
          <span className="bg-gradient-to-r from-white to-brand-cyan text-transparent bg-clip-text">antes de decidir</span>
        </h1>
        
        <p className="text-lg md:text-xl text-gray-300 max-w-3xl mx-auto mb-10 leading-relaxed">
          Importa tu modelo EPANET, mira la red en el mapa y simula cierres y escenarios. No necesitas sensores ni SCADA para empezar.
        </p>
        
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <a href="#plataforma" className="w-full sm:w-auto px-8 py-3.5 bg-brand-blue hover:bg-blue-600 text-white font-bold rounded-lg transition-colors">
            Ver qué hace
          </a>
          {CONTACT_EMAIL && (
            <a href="#contacto" className="w-full sm:w-auto px-8 py-3.5 bg-white/5 hover:bg-white/10 border border-white/10 text-white font-bold rounded-lg transition-colors">
              Contacto
            </a>
          )}
        </div>
      </motion.div>
    </section>
  );
};
