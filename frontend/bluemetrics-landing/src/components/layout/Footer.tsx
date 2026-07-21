import React from 'react';

export const Footer: React.FC = () => {
  return (
    <footer className="bg-[#0A0D14] border-t border-border-subtle py-12 text-gray-400">
      <div className="max-w-7xl mx-auto px-6 grid grid-cols-1 md:grid-cols-4 gap-8">
        <div className="col-span-1 md:col-span-1">
          <a href="#" className="flex items-center gap-2 text-2xl font-sora font-extrabold tracking-tight text-white mb-4">
            <div className="relative flex items-center justify-center w-6 h-6 rounded-md bg-brand-surface border border-border-subtle">
              <div className="w-2 h-2 bg-brand-cyan rounded-full"></div>
            </div>
            <span className="font-syncopate uppercase tracking-wider text-sm font-bold">Aquality Platform</span>
          </a>
          <p className="text-sm">El Gemelo Digital Inteligente de tu Red. by The Blue Company.</p>
        </div>
        
        <div>
          <h4 className="text-white font-bold mb-4 font-sora">Plataforma</h4>
          <ul className="space-y-2 text-sm">
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Gemelo Digital</a></li>
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Predicción de Demanda</a></li>
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Detección de Anomalías</a></li>
          </ul>
        </div>

        <div>
          <h4 className="text-white font-bold mb-4 font-sora">Soluciones</h4>
          <ul className="space-y-2 text-sm">
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Operadores</a></li>
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Municipios</a></li>
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Consultores</a></li>
          </ul>
        </div>

        <div>
          <h4 className="text-white font-bold mb-4 font-sora">Contacto</h4>
          <ul className="space-y-2 text-sm">
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Soporte</a></li>
            <li><a href="#" className="hover:text-brand-cyan transition-colors">Ventas</a></li>
          </ul>
        </div>
      </div>
      
      <div className="max-w-7xl mx-auto px-6 mt-12 pt-8 border-t border-border-subtle text-xs flex flex-col md:flex-row justify-between items-center gap-4">
        <p>&copy; {new Date().getFullYear()} The Blue Company. Todos los derechos reservados.</p>
        <div className="flex gap-4">
          <a href="#" className="hover:text-white transition-colors">Términos</a>
          <a href="#" className="hover:text-white transition-colors">Privacidad</a>
        </div>
      </div>
    </footer>
  );
};
