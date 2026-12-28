// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/** Demonstration network mark (F25, E0e): the network is not the operator's model. */
export default function DemoBadge({ className = "" }: { className?: string }) {
  return (
    <span
      title="Red de demostración: no es el modelo del operador"
      data-testid="insignia-demostracion"
      className={`inline-flex shrink-0 items-center rounded-full border border-status-warning/40 bg-status-warning/10 px-1.5 py-0.5 text-[11px] font-semibold text-status-warning ${className}`}
    >
      Red de demostración
    </span>
  );
}
