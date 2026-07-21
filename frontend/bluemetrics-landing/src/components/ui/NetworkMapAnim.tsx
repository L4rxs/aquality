import React from 'react';

export const NetworkMapAnim: React.FC = () => {
  return (
    <svg className="w-full h-full object-cover" viewBox="0 0 1000 600" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="glow" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#1E6FFF" />
          <stop offset="100%" stopColor="#00C2FF" />
        </linearGradient>
        <filter id="blur">
          <feGaussianBlur stdDeviation="4" />
        </filter>
      </defs>
      
      {/* Background subtle grid */}
      <g stroke="rgba(255,255,255,0.03)" strokeWidth="1">
        {Array.from({ length: 20 }).map((_, i) => (
          <React.Fragment key={i}>
            <line x1="0" y1={i * 50} x2="1000" y2={i * 50} />
            <line x1={i * 50} y1="0" x2={i * 50} y2="600" />
          </React.Fragment>
        ))}
      </g>

      {/* Pipes */}
      <g stroke="#1E6FFF" strokeWidth="2" strokeOpacity="0.3" fill="none">
        <path d="M 100 300 L 300 200 L 500 250 L 700 150 L 900 350" />
        <path d="M 300 200 L 400 100 L 600 50 L 800 200" />
        <path d="M 500 250 L 550 450 L 750 500 L 900 350" />
        <path d="M 100 300 L 250 450 L 450 400 L 550 450" />
      </g>

      {/* Flow animation */}
      <style>
        {`
          @keyframes flow {
            to { stroke-dashoffset: -100; }
          }
          .pipe-flow {
            stroke-dasharray: 10 15;
            animation: flow 2s linear infinite;
          }
        `}
      </style>
      <g stroke="url(#glow)" strokeWidth="3" fill="none" className="pipe-flow" filter="url(#blur)">
        <path d="M 100 300 L 300 200 L 500 250 L 700 150 L 900 350" />
        <path d="M 300 200 L 400 100 L 600 50 L 800 200" />
        <path d="M 500 250 L 550 450 L 750 500 L 900 350" />
      </g>

      {/* Nodes */}
      <g fill="#00C2FF">
        <circle cx="100" cy="300" r="4" />
        <circle cx="300" cy="200" r="6" />
        <circle cx="500" cy="250" r="5" />
        <circle cx="700" cy="150" r="8" fill="#fff" />
        <circle cx="900" cy="350" r="4" />
        <circle cx="400" cy="100" r="4" />
        <circle cx="600" cy="50" r="5" />
        <circle cx="800" cy="200" r="6" />
        <circle cx="550" cy="450" r="7" />
        <circle cx="750" cy="500" r="5" />
        <circle cx="250" cy="450" r="4" />
        <circle cx="450" cy="400" r="5" />
      </g>
    </svg>
  );
};
