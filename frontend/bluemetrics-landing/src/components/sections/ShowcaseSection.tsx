import React, { useState } from 'react';
import { motion } from 'framer-motion';

export const ShowcaseSection: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'map' | 'dashboard'>('map');

  return (
    <section className="bg-brand-black py-24 relative overflow-hidden">
      {/* Background Glow */}
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[400px] bg-brand-cyan/20 blur-[120px] rounded-full pointer-events-none"></div>

      <div className="max-w-7xl mx-auto px-6 relative z-10">
        <motion.div 
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-100px" }}
          transition={{ duration: 0.6, ease: "easeOut" }}
          className="text-center mb-16"
        >
          <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6">
            Una vista clara de <span className="text-brand-cyan">toda tu red</span>
          </h2>
          <p className="text-gray-400 text-lg max-w-2xl mx-auto">
            Explora el gemelo digital interactivo y supervisa cada indicador clave desde un panel de control unificado y predictivo.
          </p>
        </motion.div>

        {/* Tabs */}
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-100px" }}
          transition={{ duration: 0.6, delay: 0.2, ease: "easeOut" }}
          className="flex justify-center gap-4 mb-12"
        >
          <button 
            onClick={() => setActiveTab('map')}
            className={`px-6 py-3 rounded-full font-semibold transition-all ${activeTab === 'map' ? 'bg-brand-cyan text-brand-black shadow-[0_0_20px_rgba(0,194,255,0.4)]' : 'bg-white/5 text-gray-400 hover:bg-white/10 hover:text-white'}`}
          >
            Gemelo Digital
          </button>
          <button 
            onClick={() => setActiveTab('dashboard')}
            className={`px-6 py-3 rounded-full font-semibold transition-all ${activeTab === 'dashboard' ? 'bg-brand-cyan text-brand-black shadow-[0_0_20px_rgba(0,194,255,0.4)]' : 'bg-white/5 text-gray-400 hover:bg-white/10 hover:text-white'}`}
          >
            Resumen Operativo
          </button>
        </motion.div>

        {/* Image Container */}
        <motion.div 
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-100px" }}
          transition={{ duration: 0.8, delay: 0.3, ease: "easeOut" }}
          className="relative rounded-2xl border border-white/10 bg-[#0A0D14] p-2 md:p-4 shadow-[0_0_50px_rgba(0,0,0,0.8)] overflow-hidden group max-w-5xl mx-auto"
        >
          {/* Decorative browser header */}
          <div className="flex items-center gap-2 mb-4 px-2">
            <div className="w-3 h-3 rounded-full bg-[#FF5F56]"></div>
            <div className="w-3 h-3 rounded-full bg-[#FFBD2E]"></div>
            <div className="w-3 h-3 rounded-full bg-[#27C93F]"></div>
            <div className="ml-4 px-3 py-1 bg-white/5 rounded-md text-xs text-gray-500 font-mono">aquality.platform/app</div>
          </div>
          
          <div className="relative rounded-xl overflow-hidden border border-white/5 bg-brand-surface aspect-[16/9] flex items-center justify-center">
            {/* Si las imágenes no están en public/, mostrará un placeholder estético */}
            <img 
              src={activeTab === 'map' ? '/map-preview.png' : '/dashboard-preview.png'} 
              alt={activeTab === 'map' ? 'Mapa Hidráulico' : 'Dashboard Operativo'} 
              className="w-full h-full object-cover transition-opacity duration-300"
              onError={(e) => {
                const target = e.target as HTMLImageElement;
                target.style.display = 'none';
                if (target.nextElementSibling) {
                  target.nextElementSibling.classList.remove('hidden');
                }
              }}
            />
            {/* Fallback Placeholder */}
            <div className="hidden absolute inset-0 flex-col items-center justify-center text-center p-6 bg-brand-surface text-gray-400">
              <svg className="w-16 h-16 mb-4 text-white/10" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              <p className="font-semibold text-white/50 mb-2">Falta la imagen {activeTab === 'map' ? 'map-preview.png' : 'dashboard-preview.png'}</p>
              <p className="text-sm text-white/30">Guarda la captura correspondiente en la carpeta <code className="bg-black/50 px-2 py-1 rounded">frontend/bluemetrics-landing/public</code></p>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
};
