import React from 'react';
import { motion } from 'framer-motion';
import { CONTACT_EMAIL } from '../../contact';

export const CTASection: React.FC = () => {
  return (
    <section id="contacto" className="py-32 bg-brand-black relative overflow-hidden">
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[800px] bg-brand-blue/20 blur-[150px] rounded-full pointer-events-none"></div>

      <motion.div
        initial={{ opacity: 0, scale: 0.95, y: 30 }}
        whileInView={{ opacity: 1, scale: 1, y: 0 }}
        viewport={{ once: true, margin: "-100px" }}
        transition={{ duration: 0.8, ease: "easeOut" }}
        className="relative z-10 max-w-4xl mx-auto px-6 text-center"
      >
        <h2 className="font-sora text-4xl md:text-6xl font-extrabold text-white mb-6 tracking-tight">
          Empieza con tu modelo EPANET.
        </h2>
        <p className="text-xl md:text-2xl text-gray-300">
          No necesitas sensores ni SCADA para comenzar. Cuando los tengas, Aquality puede recibir sus lecturas.
        </p>
        {CONTACT_EMAIL && (
          <a href={`mailto:${CONTACT_EMAIL}`} className="inline-block mt-12 px-8 py-4 bg-brand-blue hover:bg-blue-600 text-white font-bold rounded-lg transition-colors">
            Escríbenos a {CONTACT_EMAIL}
          </a>
        )}
      </motion.div>
    </section>
  );
};
