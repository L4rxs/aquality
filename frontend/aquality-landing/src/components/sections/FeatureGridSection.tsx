import React from 'react';

const cards = [
  {
    title: "Predicción de Demanda con N-HiTS",
    desc: "Anticípate al comportamiento de tu red utilizando inteligencia artificial para predecir la demanda de agua con alta precisión.",
    img: "/Prediccion.png"
  },
  {
    title: "Balance Hídrico (IANC)",
    desc: "Genera el balance hídrico y calcula el IANC automáticamente para identificar pérdidas comerciales y técnicas en segundos.",
    img: "/Balance Hidraulico.png"
  },
  {
    title: "Escenarios What-If",
    desc: "Simula operaciones antes de actuar. Analiza el impacto de cualquier cambio en la topología de la red sin riesgos.",
    img: "/Escenarios What if.png"
  },
  {
    title: "Simula Cortes (Watermain Shutdown)",
    desc: "Identifica instantáneamente a los clientes afectados y las válvulas a cerrar ante la rotura de una tubería principal.",
    img: "/Watermain Shutdown.png"
  },
  {
    title: "Detección de Anomalías (STUMPY)",
    desc: "Identifica fugas y anomalías invisibles en el flujo a través de análisis avanzado de series temporales.",
    img: "/Anomalias.png"
  },
  {
    title: "Telecontrol Virtual",
    desc: "Opera válvulas y bombas de forma remota en tu entorno digital para validar maniobras críticas.",
    img: "/Telecontrol Virtual.png"
  },
  {
    title: "Calidad del Agua",
    desc: "Controla los niveles de cloro, la edad del agua y adapta planes de limpieza para la máxima seguridad de los usuarios.",
    img: "/Calidad del Agua.png"
  },
  {
    title: "Reportes SSPD Automatizados",
    desc: "Genera la documentación y reportes reglamentarios listos para presentar a la Superintendencia de Servicios Públicos.",
    img: "/Reportes SSPD.png"
  }
];

export const FeatureGridSection: React.FC = () => {
  return (
    <section className="bg-[#111827] py-24 border-b border-white/5">
      <div className="max-w-[1400px] mx-auto px-6">
        <div className="text-center mb-16">
          <h2 className="font-sora text-4xl md:text-5xl font-extrabold mb-6 text-white tracking-tight">
            Toma tu próxima decisión operativa con Aquality Platform.
          </h2>
          <p className="text-gray-400 text-lg md:text-xl max-w-3xl mx-auto">
            Actúa con confianza gracias a los <span className="italic text-gray-300">insights</span> del entorno digital de tu red.
          </p>
        </div>

        {/* Carousel Container */}
        <div className="flex overflow-x-auto gap-6 pb-8 snap-x snap-mandatory scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
          {cards.map((card, idx) => (
            <div key={idx} className="flex-none w-[320px] md:w-[420px] snap-center bg-[#1A2235] border border-white/5 rounded-2xl overflow-hidden hover:border-brand-cyan/40 hover:shadow-[0_0_30px_rgba(0,194,255,0.1)] transition-all duration-300 group flex flex-col h-[480px] cursor-pointer">
              
              {/* Card Image Area */}
              <div className="h-56 bg-[#0A0D14] overflow-hidden flex items-center justify-center relative border-b border-white/5">
                <img 
                  src={card.img} 
                  alt={card.title} 
                  className="w-full h-full object-cover opacity-90 group-hover:opacity-100 group-hover:scale-105 transition-all duration-700" 
                />
              </div>
              
              {/* Card Text Area */}
              <div className="p-8 flex flex-col flex-1">
                <h3 className="text-xl font-bold text-white mb-4 leading-snug">{card.title}</h3>
                <p className="text-gray-400 text-sm leading-relaxed mb-8 flex-1">
                  {card.desc}
                </p>
                <div className="text-brand-cyan text-sm font-semibold group-hover:text-white transition-colors flex items-center gap-2 mt-auto">
                  Descubre más 
                  <span className="text-lg leading-none group-hover:translate-x-1.5 transition-transform">→</span>
                </div>
              </div>
              
            </div>
          ))}
        </div>
        
        {/* Scroll Hint */}
        <div className="flex justify-center items-center gap-2 mt-4 text-gray-500 text-sm">
          <span>Desliza para ver más</span>
          <span className="animate-pulse">→</span>
        </div>
      </div>
    </section>
  );
};
