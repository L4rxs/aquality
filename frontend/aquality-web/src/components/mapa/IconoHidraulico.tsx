// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { ICONOS_HIDRAULICOS, type NombreIcono } from "@/lib/maplibre/iconosHidraulicos";

type Props = {
  nombre: NombreIcono;
  /** Válvula cerrada: corbatín relleno. */
  cerrada?: boolean;
  size?: number;
  className?: string;
  /** Texto para lectores de pantalla; sin él el ícono es decorativo. */
  titulo?: string;
};

/** Ícono hidráulico (F24a) en SVG con `currentColor`: la misma definición que dibuja el mapa. */
export default function IconoHidraulico({ nombre, cerrada = false, size = 20, className, titulo }: Props) {
  const def = ICONOS_HIDRAULICOS[nombre];
  const corbatin = "M4 10v10l8-5zM20 10v10l-8-5z";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      role={titulo ? "img" : undefined}
      aria-hidden={titulo ? undefined : true}
      aria-label={titulo}
    >
      {def.trazos.map((d) => (
        <path key={d} d={d} fill={cerrada && d === corbatin ? "currentColor" : "none"} />
      ))}
      {("rellenos" in def ? def.rellenos : [])?.map((d) => (
        <path key={d} d={d} fill="currentColor" stroke="none" />
      ))}
    </svg>
  );
}
