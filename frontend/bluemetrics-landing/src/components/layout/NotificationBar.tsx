import React, { useState, useEffect } from 'react';

export const NotificationBar: React.FC = () => {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const handleScroll = () => {
      setShow(window.scrollY > 300);
    };
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  return (
    <div className={`fixed bottom-0 left-0 right-0 z-[100] transform transition-transform duration-500 ease-in-out ${show ? 'translate-y-0' : 'translate-y-full'}`}>
      <div className="bg-gradient-to-r from-brand-blue to-brand-cyan text-white py-3 px-4 text-center text-sm md:text-base font-semibold flex flex-wrap items-center justify-center gap-4 shadow-[0_-10px_30px_rgba(30,111,255,0.2)]">
        <span>¿Tienes un modelo EPANET?</span>
        <a href="#" className="bg-white text-brand-blue px-5 py-1.5 rounded-full hover:bg-gray-100 transition-colors flex items-center gap-2 group text-sm shadow-lg">
          Úsalo en Aquality Platform 
          <span className="group-hover:translate-x-1 transition-transform">→</span>
        </a>
      </div>
    </div>
  );
};
