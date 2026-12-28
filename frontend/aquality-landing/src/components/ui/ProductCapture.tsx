import React from 'react';

export type CaptureKind = 'map' | 'shutdown' | 'scenario' | 'import';

// Capturas del producto con una red sintética (scripts/generate_large_network.py): no es la red de nadie.
// scripts/guardrails.py solo acepta estos archivos, con su huella, y solo desde este componente.
const CAPTURES: Record<CaptureKind, { src: string; alt: string }> = {
  map: {
    src: '/capturas/mapa.webp',
    alt: 'Mapa de Aquality con una red de demostración: tuberías, embalse, tanque, sectores y sentido del caudal simulado.',
  },
  shutdown: {
    src: '/capturas/cierre.webp',
    alt: 'Análisis del cierre de una tubería en una red de demostración: válvulas que se cierran y zona que queda sin servicio.',
  },
  scenario: {
    src: '/capturas/escenario.webp',
    alt: 'Comparación de presiones de un escenario en una red de demostración, con el mapa al lado.',
  },
  import: {
    src: '/capturas/importar.webp',
    alt: 'Informe previo de un archivo de EPANET antes de crear una red de demostración.',
  },
};

/** Captura real del producto. El rótulo es visible siempre: los datos son de una red de demostración. */
export const ProductCapture: React.FC<{ kind: CaptureKind; eager?: boolean }> = ({ kind, eager = false }) => (
  <figure className="relative m-0 w-full h-full bg-[#141618]">
    <img
      src={CAPTURES[kind].src}
      alt={CAPTURES[kind].alt}
      width={1600}
      height={1000}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
      className="w-full h-full object-cover object-top"
    />
    <figcaption className="absolute right-3 bottom-3 rounded bg-brand-surface border border-white/20 px-2 py-1 text-xs font-semibold text-white">
      Red de demostración
    </figcaption>
  </figure>
);
