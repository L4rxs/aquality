import React from 'react';

export type FigureKind =
  | 'network' | 'scenario' | 'shutdown' | 'balance' | 'orders' | 'anomaly' | 'quality' | 'report';

const LINE = '#4B5A73';
const BLUE = '#1E6FFF';
const CYAN = '#00C2FF';
const RED = '#FF5C5C';

const PIPES = 'M40 150 L120 90 L210 120 L300 60 M120 90 L170 40 L300 60 M210 120 L250 175 L340 150 L300 60 M40 150 L130 185 L250 175';
const NODES = [[40, 150], [120, 90], [210, 120], [300, 60], [170, 40], [250, 175], [340, 150], [130, 185]];

const Network = ({ off = [] as number[], children }: { off?: number[]; children?: React.ReactNode }) => (
  <>
    <path d={PIPES} stroke={BLUE} strokeWidth="4" fill="none" strokeLinejoin="round" />
    {children}
    {NODES.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="7" fill={off.includes(i) ? RED : CYAN} />)}
  </>
);

const Row = ({ y, w, dot }: { y: number; w: number; dot?: string }) => (
  <>
    <rect x="70" y={y} width={w} height="10" rx="5" fill={LINE} />
    {dot && <circle cx="310" cy={y + 5} r="7" fill={dot} />}
  </>
);

// Dibujos hechos a mano, sin cifras: no son capturas ni datos de ninguna red real.
const FIGURES: Record<FigureKind, React.ReactNode> = {
  network: <Network />,
  scenario: (
    <Network>
      <path d="M210 120 L300 60" stroke={RED} strokeWidth="4" strokeDasharray="8 8" />
      <path d="M210 120 L250 175 L340 150" stroke="#fff" strokeWidth="4" fill="none" />
    </Network>
  ),
  shutdown: (
    <Network off={[5, 6]}>
      <path d="M210 120 L250 175 L340 150" stroke={RED} strokeWidth="4" fill="none" />
      <circle cx="292" cy="155" r="52" fill={RED} fillOpacity="0.15" stroke={RED} strokeDasharray="6 6" />
      <path d="M222 138 l16 18 m0 -18 l-16 18" stroke="#fff" strokeWidth="4" />
    </Network>
  ),
  balance: (
    <>
      <rect x="70" y="40" width="60" height="140" rx="4" fill={BLUE} />
      <rect x="160" y="80" width="60" height="100" rx="4" fill={CYAN} />
      <rect x="250" y="40" width="60" height="40" rx="4" fill={RED} />
      <path d="M50 180 H330" stroke={LINE} strokeWidth="3" />
      <g fill="#D1D5DB" fontSize="13" textAnchor="middle">
        <text x="100" y="202">Suministrado</text><text x="190" y="202">Facturado</text><text x="280" y="202">Perdido</text>
      </g>
    </>
  ),
  orders: (
    <>
      <Row y={50} w={170} dot={CYAN} /><Row y={90} w={130} dot={CYAN} /><Row y={130} w={190} dot={RED} /><Row y={170} w={150} dot={CYAN} />
    </>
  ),
  anomaly: (
    <>
      <rect x="40" y="90" width="310" height="60" fill={LINE} fillOpacity="0.35" />
      <path d="M40 125 C70 100 90 145 120 120 S165 100 185 120 L205 40 L225 130 C260 145 300 95 350 120" stroke={CYAN} strokeWidth="4" fill="none" />
      <circle cx="205" cy="42" r="9" fill={RED} />
    </>
  ),
  quality: (
    <>
      <path d="M60 40 V180 H340" stroke={LINE} strokeWidth="3" fill="none" />
      <path d="M70 60 C130 110 200 145 330 160" stroke={CYAN} strokeWidth="4" fill="none" />
      <g fill="#D1D5DB" fontSize="13"><text x="70" y="38">Cloro</text><text x="240" y="202">Edad del agua</text></g>
    </>
  ),
  report: (
    <>
      <path d="M125 25 H235 L265 55 V200 H125 Z" fill="#1F2A3D" stroke={LINE} strokeWidth="3" />
      <path d="M145 75 H245 M145 100 H245 M145 125 H210" stroke={LINE} strokeWidth="6" strokeLinecap="round" />
      <path d="M145 170 C160 145 170 190 185 165 S205 170 215 160" stroke={CYAN} strokeWidth="4" fill="none" />
    </>
  ),
};

/** Ilustración con su rótulo de ejemplo: la página no muestra cifras ni capturas como si fueran reales. */
export const ExampleFigure: React.FC<{ kind: FigureKind; className?: string }> = ({ kind, className = '' }) => (
  <div className={`relative w-full h-full bg-[#0A0D14] ${className}`} aria-hidden="true">
    <svg className="w-full h-full p-4" viewBox="0 0 390 220" preserveAspectRatio="xMidYMid meet" fill="none">
      {FIGURES[kind]}
    </svg>
    <span className="absolute left-3 top-3 rounded bg-brand-surface border border-white/10 px-2 py-1 text-xs text-gray-300">
      Ilustración de ejemplo
    </span>
  </div>
);
