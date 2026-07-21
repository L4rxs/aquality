import React, { useState, useEffect } from 'react';

export const Navbar: React.FC = () => {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 10);
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <header className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${
      scrolled ? 'bg-brand-black/90 backdrop-blur-md border-b border-border-subtle' : 'bg-transparent border-b border-transparent'
    }`}>
      <div className="w-full px-6 lg:px-10 xl:px-16 h-24 flex items-center justify-between max-w-[1920px] mx-auto">
        {/* Logo */}
        <a href="#" className="flex items-center gap-3 group shrink-0">
          <div className="w-8 h-8 flex items-center justify-center shrink-0">
            <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full h-full">
              <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
              <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
            </svg>
          </div>
          <div className="flex flex-col ml-1">
            <span 
              className="text-white font-bold tracking-[0.1em] text-lg leading-none"
              style={{ textShadow: "-1px 0px 0px rgba(0, 194, 255, 0.7), 1px 0px 0px rgba(255, 50, 0, 0.7)" }}
            >
              AQUALITY
            </span>
            <span className="text-brand-cyan font-semibold tracking-[0.25em] text-[9px] leading-tight mt-0.5 uppercase">
              Platform
            </span>
          </div>
        </a>

        {/* Desktop Nav */}
        <div className="hidden lg:flex items-center gap-6 xl:gap-10 shrink-0">
          {[
            { label: 'Soluciones', hasDropdown: true },
            { label: 'Plataforma', hasDropdown: true },
            { label: 'Precios', hasDropdown: false },
            { label: 'Recursos', hasDropdown: true },
            { label: 'Sobre Aquality', hasDropdown: false },
          ].map((item) => (
            <a key={item.label} href="#" className="flex items-center gap-1.5 text-[15px] font-medium text-gray-200 hover:text-white transition-colors whitespace-nowrap">
              {item.label}
              {item.hasDropdown && (
                <svg className="w-3.5 h-3.5 text-gray-400 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M19 9l-7 7-7-7" />
                </svg>
              )}
            </a>
          ))}
        </div>

        {/* CTAs */}
        <div className="hidden md:flex items-center gap-6 shrink-0">
          <a href="#" className="text-[15px] font-semibold text-gray-200 hover:text-white transition-colors whitespace-nowrap">
            Iniciar sesión
          </a>
          <a href="#contacto" className="bg-[#06B6D4] hover:bg-[#0891B2] text-white text-[15px] font-bold py-2.5 px-6 rounded-lg transition-all shadow-[0_0_15px_rgba(6,182,212,0.3)] hover:shadow-[0_0_20px_rgba(6,182,212,0.5)] border border-white/10 whitespace-nowrap">
            Habla con nosotros
          </a>
        </div>
      </div>
    </header>
  );
};
