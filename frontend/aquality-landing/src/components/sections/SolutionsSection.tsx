import React from 'react';

export const SolutionsSection: React.FC = () => {
  const solutions = [
    { 
      title: "Observa el impacto de tus decisiones", 
      desc: "Analiza el impacto de aislar tuberías, válvulas o cambios de demanda antes de realizar la operación en el terreno.",
      imageClass: "bg-gradient-to-br from-[#1E6FFF]/20 to-[#00C2FF]/10",
      svg: (
        <svg className="w-full h-full opacity-60" viewBox="0 0 400 250" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M50 200L150 100L250 150L350 50" stroke="#00C2FF" strokeWidth="2" strokeDasharray="4 4"/>
          <circle cx="150" cy="100" r="6" fill="#1E6FFF"/>
          <circle cx="250" cy="150" r="6" fill="#1E6FFF"/>
          <rect x="140" y="70" width="80" height="20" rx="4" fill="#151B27" stroke="rgba(255,255,255,0.1)"/>
          <text x="180" y="84" fill="white" fontSize="10" textAnchor="middle">Válvula cerrada</text>
        </svg>
      )
    },
    { 
      title: "Anticipa roturas y anomalías", 
      desc: "Supervisa el comportamiento de la red y recibe alertas proactivas cuando los patrones de flujo y presión sean inusuales.",
      imageClass: "bg-gradient-to-br from-[#00C2FF]/20 to-[#1E6FFF]/10",
      svg: (
        <svg className="w-full h-full opacity-60" viewBox="0 0 400 250" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M0 150 C 100 150, 150 200, 200 100 C 250 0, 300 200, 400 150" stroke="#1E6FFF" strokeWidth="2"/>
          <circle cx="200" cy="100" r="15" fill="#FF4444" fillOpacity="0.2"/>
          <circle cx="200" cy="100" r="4" fill="#FF4444"/>
          <rect x="160" y="50" width="80" height="20" rx="4" fill="#151B27" stroke="rgba(255,255,255,0.1)"/>
          <text x="200" y="64" fill="#FF4444" fontSize="10" textAnchor="middle">Anomalía detectada</text>
        </svg>
      )
    },
    { 
      title: "Automatiza el balance hídrico", 
      desc: "Calcula las pérdidas comerciales y técnicas automáticamente para cumplir con los requerimientos regulatorios sin esfuerzo.",
      imageClass: "bg-gradient-to-br from-[#1E6FFF]/10 to-[#00C2FF]/20",
      svg: (
        <svg className="w-full h-full opacity-60" viewBox="0 0 400 250" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="100" y="100" width="50" height="100" fill="#1E6FFF" fillOpacity="0.8"/>
          <rect x="175" y="140" width="50" height="60" fill="#00C2FF" fillOpacity="0.8"/>
          <rect x="250" y="170" width="50" height="30" fill="#FF4444" fillOpacity="0.8"/>
          <text x="125" y="90" fill="white" fontSize="12" textAnchor="middle">Suministro</text>
          <text x="200" y="130" fill="white" fontSize="12" textAnchor="middle">Facturado</text>
          <text x="275" y="160" fill="white" fontSize="12" textAnchor="middle">IANC</text>
        </svg>
      )
    }
  ];

  return (
    <section className="py-24 bg-[#0A0D14] border-t border-border-subtle">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="font-sora text-3xl md:text-5xl font-bold mb-6">
            Soluciones para cada <span className="text-brand-blue">desafío.</span>
          </h2>
          <p className="text-gray-400 text-lg">
            Plataforma integral de modelación y análisis para operadores de redes de acueducto.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {solutions.map((s, i) => (
            <div key={i} className="flex flex-col bg-brand-surface rounded-2xl border border-border-subtle hover:border-brand-blue/50 transition-colors group overflow-hidden h-full">
              {/* Imagen/Mockup (mitad superior) */}
              <div className={`h-48 w-full relative border-b border-border-subtle ${s.imageClass} flex items-center justify-center overflow-hidden`}>
                <div className="absolute inset-0 bg-[#0A0D14]/40 mix-blend-overlay"></div>
                <div className="relative z-10 w-full h-full flex items-center justify-center">
                  {s.svg}
                </div>
              </div>
              
              {/* Contenido (mitad inferior) */}
              <div className="p-8 flex flex-col flex-1">
                <h3 className="text-xl font-sora font-bold text-white mb-4 leading-snug">{s.title}</h3>
                <p className="text-gray-400 leading-relaxed text-sm mb-8 flex-1">{s.desc}</p>
                <a href="#" className="text-brand-cyan font-semibold hover:text-white transition-colors mt-auto flex items-center gap-2 text-sm">
                  Descubre más <span aria-hidden="true">&rarr;</span>
                </a>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
