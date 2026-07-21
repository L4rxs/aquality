import React from 'react';

export const AISection: React.FC = () => {
  return (
    <section className="py-24 bg-brand-black overflow-hidden">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-brand-cyan/30 bg-brand-cyan/10 text-brand-cyan text-xs font-bold tracking-wider uppercase mb-6 shadow-[0_0_10px_rgba(0,194,255,0.2)]">
            <div className="w-2 h-2 rounded-full bg-brand-cyan animate-pulse"></div>
            Modelos Predictivos
          </div>
          <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6 leading-tight">
            La IA que predice lo que <span className="text-brand-cyan">aún no pasó.</span>
          </h2>
          <p className="text-gray-300 text-lg mb-8 leading-relaxed">
            Entrenada con datos históricos, Aquality Platform anticipa roturas y anomalías en el flujo con alta precisión. Detecta patrones invisibles para el ojo humano y recibe alertas proactivas.
          </p>
          <div className="grid grid-cols-2 gap-6">
            <div className="bg-brand-surface p-4 rounded-xl border border-border-subtle">
              <h4 className="text-brand-cyan font-bold font-sora mb-2">95%</h4>
              <p className="text-sm text-gray-400">Precisión en predicción de caudal</p>
            </div>
            <div className="bg-brand-surface p-4 rounded-xl border border-border-subtle">
              <h4 className="text-brand-cyan font-bold font-sora mb-2">&lt; 1hr</h4>
              <p className="text-sm text-gray-400">Tiempo de detección de anomalías</p>
            </div>
          </div>
        </div>
        <div className="relative">
          <div className="absolute inset-0 bg-brand-cyan/10 blur-[100px] rounded-full"></div>
          {/* Mockup Chart */}
          <div className="relative bg-brand-surface border border-border-subtle rounded-2xl p-6 shadow-2xl">
            <h3 className="text-white font-sora font-semibold mb-6">Predicción de Demanda (24h)</h3>
            <div className="h-48 w-full flex items-end gap-2">
              {Array.from({ length: 24 }).map((_, i) => (
                <div 
                  key={i} 
                  className={`w-full rounded-t-sm ${i > 18 ? 'bg-brand-cyan/80 animate-pulse' : 'bg-brand-blue/40'}`} 
                  style={{ height: `${Math.max(20, Math.random() * 100)}%` }}
                ></div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
