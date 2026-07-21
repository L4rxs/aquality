import React from 'react';

export const SocialProofSection: React.FC = () => {
  const companies = [
    { name: "Acueducto de Bogotá", domain: "acueducto.com.co" },
    { name: "EPM", domain: "epm.com.co" },
    { name: "EMCALI", domain: "emcali.com.co" },
    { name: "Triple A", domain: "aaa.com.co" },
    { name: "Aguas de Cartagena", domain: "acuacar.com" },
    { name: "EMPAS", domain: "empas.gov.co" },
    { name: "Acuavalle", domain: "acuavalle.gov.co" },
    { name: "IBAL", domain: "ibal.gov.co" },
    { name: "Empocaldas", domain: "empocaldas.com.co" }
  ];

  return (
    <section className="bg-[#0A0D14] py-12 border-y border-border-subtle overflow-hidden relative">
      <style>
        {`
          @keyframes custom-marquee {
            0% { transform: translateX(0); }
            100% { transform: translateX(-50%); }
          }
          .custom-animate-marquee {
            animation: custom-marquee 40s linear infinite;
          }
          .custom-animate-marquee:hover {
            animation-play-state: paused;
          }
        `}
      </style>
      
      <div className="absolute inset-y-0 left-0 w-32 bg-gradient-to-r from-[#0A0D14] to-transparent z-10 pointer-events-none"></div>
      <div className="absolute inset-y-0 right-0 w-32 bg-gradient-to-l from-[#0A0D14] to-transparent z-10 pointer-events-none"></div>
      
      <div className="max-w-7xl mx-auto px-6 text-center mb-8 relative z-20">
        <p className="text-sm font-medium text-gray-400 uppercase tracking-widest">Confían en Aquality Platform</p>
      </div>

      <div className="flex w-max custom-animate-marquee">
        <div className="flex items-center gap-16 px-8">
          {[...companies, ...companies].map((company, index) => (
            <div key={index} className="flex items-center gap-3 justify-center opacity-60 grayscale hover:grayscale-0 hover:opacity-100 transition-all duration-500 cursor-default">
              <div className="w-10 h-10 rounded-full bg-white flex items-center justify-center p-1 shadow-lg shrink-0">
                <img 
                  src={`https://t3.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=http://${company.domain}&size=128`} 
                  alt={`Logo de ${company.name}`}
                  className="w-full h-full object-contain rounded-full"
                  onError={(e) => {
                    const target = e.target as HTMLImageElement;
                    // Fallback to a generated initials avatar if API fails
                    target.src = `https://ui-avatars.com/api/?name=${encodeURIComponent(company.name)}&background=0A0D14&color=fff&size=128&bold=true`;
                  }}
                />
              </div>
              <span className="font-sora font-bold text-xl text-gray-200 whitespace-nowrap tracking-wide">
                {company.name}
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
