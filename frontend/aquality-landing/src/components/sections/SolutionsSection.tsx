import React from 'react';

const people = [
  { title: 'Operación', desc: 'Presiones y alertas de la red, cierres con su zona afectada y contingencias simuladas antes de salir a campo.' },
  { title: 'Ingeniería', desc: 'Modelo con historial de versiones, calibración que solo se aplica con aprobación de una persona y auditoría de diseños contra la norma.' },
  { title: 'Gerencia', desc: 'Balance hídrico, indicadores e informes en PDF. Cuando falta un dato, la pantalla dice «Sin datos».' },
];

export const SolutionsSection: React.FC = () => {
  return (
    <section className="py-24 bg-[#0A0D14] border-t border-border-subtle">
      <div className="max-w-7xl mx-auto px-6">
        <h2 className="font-sora text-3xl md:text-5xl font-bold mb-16 text-center">
          Para cada <span className="text-brand-blue">equipo.</span>
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {people.map((p) => (
            <div key={p.title} className="p-8 bg-brand-surface rounded-2xl border border-border-subtle">
              <h3 className="text-xl font-sora font-bold text-white mb-4">{p.title}</h3>
              <p className="text-gray-300 leading-relaxed text-sm">{p.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
