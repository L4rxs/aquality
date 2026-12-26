// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { HYDRAULIC_ICONS, type IconName } from "@/lib/maplibre/hydraulicIcons";

type Props = {
  name: IconName;
  /** Closed valve: filled bow tie. */
  closed?: boolean;
  size?: number;
  className?: string;
  /** Text for screen readers; without it the icon is decorative. */
  title?: string;
};

/** Hydraulic icon (F24a) in SVG with `currentColor`: the same definition the map draws. */
export default function HydraulicIcon({ name, closed = false, size = 20, className, title }: Props) {
  const def = HYDRAULIC_ICONS[name];
  const bowtie = "M4 10v10l8-5zM20 10v10l-8-5z";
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
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      {def.strokes.map((d) => (
        <path key={d} d={d} fill={closed && d === bowtie ? "currentColor" : "none"} />
      ))}
      {("fills" in def ? def.fills : [])?.map((d) => (
        <path key={d} d={d} fill="currentColor" stroke="none" />
      ))}
    </svg>
  );
}
