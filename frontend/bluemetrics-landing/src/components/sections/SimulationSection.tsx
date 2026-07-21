import React from 'react';

export const SimulationSection: React.FC = () => {
  return (
    <section className="py-24 bg-[#0A0D14] overflow-hidden">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
        <div className="order-2 lg:order-1 relative">
          <div className="absolute inset-0 bg-brand-blue/20 blur-[100px] rounded-full"></div>
          <div className="relative bg-brand-surface border border-border-subtle rounded-2xl p-2 shadow-2xl">
            <div className="bg-brand-black rounded-xl aspect-video flex flex-col border border-border-subtle overflow-hidden">
              {/* Mockup Toolbar */}
              <div className="h-8 border-b border-border-subtle flex items-center px-4 gap-2 bg-[#1A1D24]">
                <div className="w-2.5 h-2.5 rounded-full bg-red-500/80"></div>
                <div className="w-2.5 h-2.5 rounded-full bg-yellow-500/80"></div>
                <div className="w-2.5 h-2.5 rounded-full bg-green-500/80"></div>
              </div>
              {/* Mockup Body */}
              <div className="flex-1 p-6 flex flex-col justify-center">
                 <div className="space-y-4">
                    <div className="h-4 bg-brand-surface rounded w-3/4"></div>
                    <div className="h-4 bg-brand-blue/50 rounded w-1/2"></div>
                    <div className="h-4 bg-brand-cyan/50 rounded w-5/6"></div>
                 </div>
              </div>
            </div>
          </div>
        </div>
        <div className="order-1 lg:order-2">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-brand-blue/30 bg-brand-blue/10 text-brand-blue text-xs font-bold tracking-wider uppercase mb-6">
            Escenarios What-If
          </div>
          <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6 leading-tight">
            Simula antes de <span className="text-brand-blue">actuar.</span>
          </h2>
          <p className="text-gray-300 text-lg mb-8 leading-relaxed">
            ¿Qué pasa si cierras una válvula? ¿O si aumenta la demanda un 20%? Crea escenarios hipotéticos y observa el impacto en la presión y el caudal antes de tomar decisiones en el mundo real.
          </p>
          <a href="#" className="text-brand-cyan font-bold hover:text-white transition-colors flex items-center gap-2">
            Descubre el motor de simulación <span aria-hidden="true">&rarr;</span>
          </a>
        </div>
      </div>
    </section>
  );
};
