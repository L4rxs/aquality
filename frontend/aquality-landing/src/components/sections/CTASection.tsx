import React from 'react';
import { motion } from 'framer-motion';

export const CTASection: React.FC = () => {
  return (
    <section id="contacto" className="py-32 bg-brand-black relative overflow-hidden">
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[800px] bg-brand-blue/20 blur-[150px] rounded-full pointer-events-none"></div>
      
      <motion.div 
        initial={{ opacity: 0, scale: 0.95, y: 30 }}
        whileInView={{ opacity: 1, scale: 1, y: 0 }}
        viewport={{ once: true, margin: "-100px" }}
        transition={{ duration: 0.8, ease: "easeOut" }}
        className="relative z-10 max-w-4xl mx-auto px-6 text-center"
      >
        <h2 className="font-sora text-5xl md:text-7xl font-extrabold text-white mb-6 tracking-tight">
          Empieza hoy.
        </h2>
        <p className="text-xl md:text-2xl text-gray-300 mb-12">
          Sin sensores, sin SCADA. Solo sube tu modelo EPANET y Aquality Platform hace el resto.
        </p>
        
        <form className="max-w-md mx-auto space-y-4" onSubmit={(e) => e.preventDefault()}>
          <input 
            type="email" 
            placeholder="Tu correo electrónico profesional" 
            className="w-full px-6 py-4 bg-brand-surface border border-border-subtle rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-brand-blue transition-colors"
          />
          <button type="submit" className="w-full px-6 py-4 bg-brand-blue hover:bg-blue-600 text-white font-bold rounded-lg transition-all shadow-[0_0_20px_rgba(30,111,255,0.4)] hover:shadow-[0_0_30px_rgba(30,111,255,0.6)]">
            Solicitar acceso prioritario
          </button>
        </form>
        <p className="text-gray-500 text-sm mt-6">
          Únete a la lista de espera exclusiva. Cupos limitados.
        </p>
      </motion.div>
    </section>
  );
};
