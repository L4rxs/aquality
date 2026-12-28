import React from 'react';
import { ProductCapture } from '../ui/ProductCapture';

export const SimulationSection: React.FC = () => {
  return (
    <section id="simulacion" className="py-24 bg-[#0A0D14] overflow-hidden">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 lg:grid-cols-2 gap-16 items-center">
        <div className="order-2 lg:order-1 relative">
          <div className="absolute inset-0 bg-brand-blue/20 blur-[100px] rounded-full"></div>
          <div className="relative bg-brand-surface border border-border-subtle rounded-2xl p-2 shadow-2xl">
            <div className="rounded-xl aspect-[16/10] border border-border-subtle overflow-hidden">
              <ProductCapture kind="scenario" />
            </div>
          </div>
        </div>
        <div className="order-1 lg:order-2">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-brand-blue/30 bg-brand-blue/10 text-brand-blue text-xs font-bold tracking-wider uppercase mb-6">
            Escenarios
          </div>
          <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6 leading-tight">
            Simula antes de <span className="text-brand-blue">actuar.</span>
          </h2>
          <p className="text-gray-300 text-lg mb-8 leading-relaxed">
            ¿Qué pasa si cierras una válvula? ¿O si aumenta la demanda? Crea escenarios hipotéticos y observa el impacto en la presión y el caudal antes de decidir en campo.
          </p>
        </div>
      </div>
    </section>
  );
};
