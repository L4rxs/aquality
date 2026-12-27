import React from 'react';
import { ExampleFigure, type FigureKind } from '../ui/ExampleFigure';

const cards: { title: string; desc: string; figure: FigureKind }[] = [
  {
    title: "Escenarios",
    desc: "Cierra una válvula, cambia la demanda o apaga una bomba en el modelo, y mira cómo responden la presión y el caudal.",
    figure: "scenario"
  },
  {
    title: "Cierres de tubería",
    desc: "Elige un tramo y Aquality identifica las válvulas de aislamiento y dibuja la zona que se quedaría sin servicio.",
    figure: "shutdown"
  },
  {
    title: "Balance hídrico (IANC)",
    desc: "Calcula el índice de agua no contabilizada a partir del agua suministrada y la facturación que cargas.",
    figure: "balance"
  },
  {
    title: "Registro de órdenes",
    desc: "Aquality registra órdenes con simulación previa y advierte su riesgo. No actúa sobre equipos: la maniobra la hace tu personal.",
    figure: "orders"
  },
  {
    title: "Anomalías en las series",
    desc: "Si conectas sensores, señala los patrones que se apartan de lo habitual para que tu equipo los revise. Sin sensores, dice «Sin datos».",
    figure: "anomaly"
  },
  {
    title: "Calidad del agua simulada",
    desc: "Estima el cloro residual y la edad del agua en la red. Son resultados de simulación, no muestras de laboratorio.",
    figure: "quality"
  },
  {
    title: "Auditoría de diseños",
    desc: "Revisa diseños y ampliaciones contra la Resolución 0330 de 2017 y la 0799 de 2021, y cita el artículo de cada hallazgo.",
    figure: "network"
  },
  {
    title: "Reportes firmados",
    desc: "Prepara informes en PDF que un ingeniero revisa y firma, con una huella para comprobar que no cambiaron.",
    figure: "report"
  }
];

export const FeatureGridSection: React.FC = () => {
  return (
    <section className="bg-[#111827] py-24 border-b border-white/5">
      <div className="max-w-[1400px] mx-auto px-6">
        <div className="text-center mb-16">
          <h2 className="font-sora text-4xl md:text-5xl font-extrabold mb-6 text-white tracking-tight">
            Lo que hace hoy.
          </h2>
          <p className="text-gray-400 text-lg md:text-xl max-w-3xl mx-auto">
            Aquality ayuda a decidir. Las decisiones y las maniobras son siempre de las personas.
          </p>
        </div>

        {/* Carousel Container */}
        <div tabIndex={0} role="region" aria-label="Funciones de Aquality" className="flex overflow-x-auto gap-6 pb-8 snap-x snap-mandatory scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
          {cards.map((card, idx) => (
            <div key={idx} className="flex-none w-[320px] md:w-[420px] snap-center bg-[#1A2235] border border-white/5 rounded-2xl overflow-hidden hover:border-brand-cyan/40 hover:shadow-[0_0_30px_rgba(0,194,255,0.1)] transition-all duration-300 flex flex-col">
              
              {/* Card Image Area */}
              <div className="h-56 bg-[#0A0D14] overflow-hidden flex items-center justify-center relative border-b border-white/5">
                <ExampleFigure kind={card.figure} />
              </div>
              
              {/* Card Text Area */}
              <div className="p-8 flex flex-col flex-1">
                <h3 className="text-xl font-bold text-white mb-4 leading-snug">{card.title}</h3>
                <p className="text-gray-400 text-sm leading-relaxed">
                  {card.desc}
                </p>
              </div>
              
            </div>
          ))}
        </div>
        
        {/* Scroll Hint */}
        <div className="flex justify-center items-center gap-2 mt-4 text-gray-400 text-sm">
          <span>Desliza para ver más</span>
          <span className="animate-pulse">→</span>
        </div>
      </div>
    </section>
  );
};
