import React from 'react';

const steps = [
  { name: 'Volumen suministrado', text: 'El agua que entra a la red, según tu macromedición.', color: 'text-white' },
  { name: 'Volumen facturado', text: 'El agua registrada en la facturación que cargas en CSV.', color: 'text-brand-cyan' },
  { name: 'IANC', text: 'El índice de agua no contabilizada que resulta de comparar los dos.', color: 'text-white' },
];

export const BalanceSection: React.FC = () => {
  return (
    <section id="balance" className="py-24 bg-brand-surface overflow-hidden border-y border-border-subtle">
      <div className="max-w-7xl mx-auto px-6 text-center">
        <h2 className="font-sora text-4xl md:text-5xl font-bold mb-6">
          Balance hídrico <span className="text-brand-blue">con tus datos.</span>
        </h2>
        <p className="text-gray-300 text-lg max-w-3xl mx-auto mb-16">
          Aquality compara el agua suministrada con la facturada y calcula el IANC. Si falta la macromedición, lo dice y marca el resultado como estimación.
        </p>
        <div className="bg-brand-black max-w-4xl mx-auto rounded-2xl border border-border-subtle p-6 md:p-8 grid grid-cols-1 md:grid-cols-3 gap-6">
          {steps.map((s) => (
            <div key={s.name} className="p-6 bg-brand-surface rounded-xl border border-border-subtle">
              <h3 className={`text-xl font-sora font-bold mb-2 ${s.color}`}>{s.name}</h3>
              <p className="text-gray-300 text-sm">{s.text}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
