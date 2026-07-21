import React from 'react';

export const EpanetSection: React.FC = () => {
  return (
    <section className="py-24 bg-brand-black overflow-hidden">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-brand-blue/30 bg-brand-blue/10 text-brand-blue text-xs font-bold tracking-wider uppercase mb-6">
            Gemelo Digital en Minutos
          </div>
          <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6 leading-tight">
            Tu red EPANET, <span className="text-brand-cyan">viva al instante.</span>
          </h2>
          <p className="text-gray-300 text-lg mb-8 leading-relaxed">
            Sube tu archivo .INP y Aquality Platform construirá automáticamente un gemelo digital navegable. Sin necesidad de costosas integraciones SCADA o despliegue de IoT.
          </p>
          <ul className="space-y-4 text-gray-300">
            <li className="flex items-start gap-3">
              <svg className="w-6 h-6 text-brand-cyan shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 13l4 4L19 7"/></svg>
              <span>Importación directa de modelos EPANET (.INP)</span>
            </li>
            <li className="flex items-start gap-3">
              <svg className="w-6 h-6 text-brand-cyan shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 13l4 4L19 7"/></svg>
              <span>Generación automática de topología GIS</span>
            </li>
          </ul>
        </div>
        <div className="relative">
          <div className="absolute inset-0 bg-brand-cyan/20 blur-[100px] rounded-full"></div>
          <div className="relative bg-brand-surface border border-border-subtle rounded-2xl p-2 shadow-2xl">
            <div className="bg-[#0A0D14] rounded-xl aspect-video flex items-center justify-center border border-border-subtle overflow-hidden">
              <div className="text-center">
                <div className="w-16 h-16 bg-brand-blue/20 text-brand-blue rounded-full flex items-center justify-center mx-auto mb-4 border border-brand-blue/50">
                  <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/></svg>
                </div>
                <p className="font-sora font-semibold text-gray-400">Arrastra tu archivo .INP aquí</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
