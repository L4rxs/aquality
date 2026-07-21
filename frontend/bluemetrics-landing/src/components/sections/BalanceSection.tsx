import React from 'react';

export const BalanceSection: React.FC = () => {
  return (
    <section className="py-24 bg-brand-surface overflow-hidden border-y border-border-subtle">
      <div className="max-w-7xl mx-auto px-6 text-center">
        <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6">
          Balance hídrico <span className="text-brand-blue">sin estrés.</span>
        </h2>
        <p className="text-gray-300 text-lg max-w-3xl mx-auto mb-16">
          Olvídate de las hojas de cálculo interminables. Aquality Platform genera reportes de IANC y balances normativos listos para la SSPD.
        </p>
        <div className="bg-brand-black max-w-4xl mx-auto rounded-2xl border border-border-subtle p-8 shadow-2xl relative">
          <div className="absolute inset-0 bg-brand-blue/5 blur-[50px] rounded-full"></div>
          <div className="relative grid grid-cols-1 md:grid-cols-3 gap-8">
            <div className="text-center p-6 bg-brand-surface rounded-xl border border-border-subtle">
              <p className="text-gray-400 text-sm mb-2">Volumen Suministrado</p>
              <p className="text-3xl font-sora font-bold text-white">12.4M <span className="text-sm font-normal text-gray-500">m³</span></p>
            </div>
            <div className="text-center p-6 bg-brand-surface rounded-xl border border-border-subtle">
              <p className="text-gray-400 text-sm mb-2">Volumen Facturado</p>
              <p className="text-3xl font-sora font-bold text-brand-cyan">9.1M <span className="text-sm font-normal text-brand-cyan/50">m³</span></p>
            </div>
            <div className="text-center p-6 bg-brand-surface rounded-xl border border-red-500/20">
              <p className="text-gray-400 text-sm mb-2">IANC</p>
              <p className="text-3xl font-sora font-bold text-red-400">26.6 <span className="text-sm font-normal text-red-400/50">%</span></p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
