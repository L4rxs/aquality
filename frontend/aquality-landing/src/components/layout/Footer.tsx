import React from 'react';

export const Footer: React.FC = () => {
  return (
    <footer className="bg-[#0A0D14] border-t border-border-subtle py-12 text-gray-400">
      <div className="max-w-7xl mx-auto px-6 flex flex-col md:flex-row justify-between gap-8">
        <div>
          <p className="font-bold uppercase tracking-wider text-sm text-white mb-3">Aquality Platform</p>
          <p className="text-sm max-w-sm">Gemelo digital hidráulico para redes de acueducto. Las ilustraciones de esta página son ejemplos.</p>
        </div>
        <nav aria-label="Secciones" className="flex flex-wrap gap-x-6 gap-y-3 text-sm">
          <a href="#plataforma" className="hover:text-brand-cyan transition-colors">Plataforma</a>
          <a href="#epanet" className="hover:text-brand-cyan transition-colors">EPANET</a>
          <a href="#simulacion" className="hover:text-brand-cyan transition-colors">Simulación</a>
          <a href="#balance" className="hover:text-brand-cyan transition-colors">Balance</a>
        </nav>
      </div>
      <p className="max-w-7xl mx-auto px-6 mt-10 pt-8 border-t border-border-subtle text-xs">
        &copy; {new Date().getFullYear()} Aquality S.A.S. (en constitución). Todos los derechos reservados.
      </p>
    </footer>
  );
};
