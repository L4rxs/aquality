import React, { useRef } from 'react';
import { motion, useScroll, useMotionValueEvent } from 'framer-motion';
import { ExampleFigure } from '../ui/ExampleFigure';
import { ProductCapture, type CaptureKind } from '../ui/ProductCapture';

// Sin captura (`null`): el balance necesita macromedición y la red de demostración no la tiene
const features: { title: string; desc: string; capture: CaptureKind | null }[] = [
  {
    title: "Mira tu red en el mapa",
    desc: "Tuberías, válvulas, bombas y tanques de tu modelo EPANET, con las presiones de la última simulación y el nivel de confianza de cada punto.",
    capture: "map"
  },
  {
    title: "Simula las operaciones antes de actuar",
    desc: "Prueba escenarios hipotéticos sobre el modelo y compara el resultado con la situación de partida.",
    capture: "scenario"
  },
  {
    title: "Prepara el cierre de una tubería",
    desc: "Aquality identifica las válvulas que aíslan el tramo y la zona que quedaría afectada. El cierre lo hace tu personal en campo.",
    capture: "shutdown"
  },
  {
    title: "Calcula el balance hídrico",
    desc: "Compara el agua suministrada con la facturada y obtén el IANC. Si falta un dato, lo dice en lugar de inventarlo.",
    capture: null
  }
];

export const FeatureSplitSection: React.FC = () => {
  const targetRef = useRef<HTMLDivElement>(null);
  const [activeIndex, setActiveIndex] = React.useState(0);

  const { scrollYProgress } = useScroll({
    target: targetRef,
    offset: ["start start", "end end"]
  });

  useMotionValueEvent(scrollYProgress, "change", (latest) => {
    if (latest < 0.25) setActiveIndex(0);
    else if (latest < 0.5) setActiveIndex(1);
    else if (latest < 0.75) setActiveIndex(2);
    else setActiveIndex(3);
  });

  return (
    <section id="plataforma" ref={targetRef} className="bg-[#0A0D14] relative lg:h-[400vh]">
      <div className="py-24 lg:py-0 lg:sticky lg:top-0 lg:h-screen flex flex-col justify-center overflow-hidden border-b border-white/5">
        <div className="max-w-7xl w-full mx-auto px-6">
          
          <motion.div 
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.6, ease: "easeOut" }}
            className="text-center mb-10 md:mb-16 mt-8"
          >
            <h2 className="font-sora text-4xl md:text-5xl font-extrabold mb-6 text-white tracking-tight">
              Del modelo a la decisión.
            </h2>
            <p className="text-gray-400 text-lg md:text-xl max-w-3xl mx-auto">
              Prueba las operaciones en el gemelo digital antes de llevarlas al terreno.
            </p>
          </motion.div>

          <div className="grid lg:grid-cols-12 gap-10 lg:gap-16 items-center">
            {/* Left: Image Container */}
            <motion.div 
              initial={{ opacity: 0, x: -40 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.8, delay: 0.2, ease: "easeOut" }}
              className="lg:col-span-7 relative rounded-2xl border border-white/10 bg-[#111827] overflow-hidden shadow-[0_0_40px_rgba(0,0,0,0.8)] aspect-[16/10] flex items-center justify-center"
            >
              {features.map((feature, idx) => (
                <div
                  key={idx}
                  className={`absolute inset-0 transition-opacity duration-700 ease-in-out ${
                    activeIndex === idx ? 'opacity-100 z-10' : 'opacity-0 z-0'
                  }`}
                >
                  {feature.capture ? <ProductCapture kind={feature.capture} eager={idx === 0} /> : <ExampleFigure kind="balance" />}
                </div>
              ))}
            </motion.div>

            {/* Right: Interactive Text Blocks */}
            <motion.div 
              initial={{ opacity: 0, x: 40 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.8, delay: 0.3, ease: "easeOut" }}
              className="lg:col-span-5 flex flex-col gap-2 relative"
            >
              <div className="absolute left-[23px] top-8 bottom-8 w-px bg-white/10 hidden md:block"></div>
              
              {features.map((feature, idx) => {
                const isActive = activeIndex === idx;
                return (
                  <div 
                    key={idx} 
                    onClick={() => setActiveIndex(idx)}
                    className={`relative cursor-pointer pl-14 py-4 md:py-6 pr-6 rounded-2xl transition-all duration-300 ${isActive ? 'bg-[#1A2235]' : 'hover:bg-white/5'}`}
                  >
                    <div className={`absolute left-[19px] top-[26px] md:top-[34px] w-2.5 h-2.5 rounded-full transition-all duration-500 ${isActive ? 'bg-brand-cyan shadow-[0_0_12px_rgba(0,194,255,1)] scale-125' : 'bg-gray-600'}`}></div>
                    
                    <h3 className={`text-xl md:text-2xl font-bold mb-2 md:mb-3 transition-colors duration-300 ${isActive ? 'text-white' : 'text-gray-500'}`}>
                      {feature.title}
                    </h3>
                    
                    <div className={`grid transition-all duration-500 ease-in-out ${isActive ? 'grid-rows-[1fr] opacity-100' : 'lg:grid-rows-[0fr] lg:opacity-0'}`}>
                      <div className="overflow-hidden">
                        <p className="text-gray-400 leading-relaxed pt-1 text-sm md:text-base">
                          {feature.desc}
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </motion.div>
          </div>
        </div>
      </div>
    </section>
  );
};
