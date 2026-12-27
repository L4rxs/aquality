import React, { useState, useEffect } from 'react';
import { CONTACT_EMAIL } from '../../contact';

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
            { label: 'Plataforma', href: '#plataforma' },
            { label: 'EPANET', href: '#epanet' },
            { label: 'Simulación', href: '#simulacion' },
            { label: 'Balance', href: '#balance' },
          ].map((item) => (
            <a key={item.label} href={item.href} className="text-[15px] font-medium text-gray-200 hover:text-white transition-colors whitespace-nowrap">
              {item.label}
            </a>
          ))}
        </div>

        {CONTACT_EMAIL && (
          <a href="#contacto" className="hidden md:block bg-brand-blue hover:bg-blue-600 text-white text-[15px] font-bold py-2.5 px-6 rounded-lg transition-colors whitespace-nowrap">
            Contacto
          </a>
        )}
      </div>
    </header>
  );
};
