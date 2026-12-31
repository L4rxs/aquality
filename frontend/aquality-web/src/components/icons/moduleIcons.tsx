// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

/**
 * Aquality's own module icons: 24 px grid, 1.5 px stroke, drawn with the pieces of a
 * water network. The structure takes the text colour; one accent element says what the
 * module does and takes `--icon-accent`, which the launcher sets to show its status.
 */
export type ModuleIcon = (props: { className?: string }) => React.JSX.Element;

const ACCENT = "var(--icon-accent, currentColor)";

function moduleIcon(name: string, drawing: React.ReactNode): ModuleIcon {
  const Icon: ModuleIcon = ({ className }) => (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {drawing}
    </svg>
  );
  (Icon as React.FC).displayName = name;
  return Icon;
}

export const OperationsCenterIcon = moduleIcon(
  "OperationsCenterIcon",
  <>
    <path d="M12 4v4.5M12 15.5V20M5 8l4 2.2M15 13.8l4 2.2M5 16l4-2.2M15 10.2L19 8" />
    <circle fill="currentColor" stroke="none" cx="12" cy="4" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="12" cy="20" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="5" cy="8" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="19" cy="16" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="5" cy="16" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="19" cy="8" r="1.3" />
    <path fill={ACCENT} stroke="none" d="M12 8.6s-3 3.2-3 5a3 3 0 0 0 6 0c0-1.8-3-5-3-5z" />
  </>
);

export const MapIcon = moduleIcon(
  "MapIcon",
  <>
    <rect x="2.8" y="2.8" width="18.4" height="18.4" rx="3" strokeDasharray="2 2.5" opacity="0.45" />
    <path d="M5.5 17.5L9.5 12.5L15 14.5L18.5 7.5M9.5 12.5L8 6.5M15 14.5l1.5 4" />
    <circle fill="currentColor" stroke="none" cx="5.5" cy="17.5" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="9.5" cy="12.5" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="8" cy="6.5" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="18.5" cy="7.5" r="1.3" />
    <circle stroke={ACCENT} cx="15" cy="14.5" r="2.2" />
  </>
);

export const TelemetryIcon = moduleIcon(
  "TelemetryIcon",
  <>
    <path d="M2.5 20h19M12 20v-5.5" />
    <circle cx="12" cy="10" r="4.2" />
    <path d="M12 10l2.3-2" />
    <circle fill="currentColor" stroke="none" cx="12" cy="10" r="0.9" />
    <path stroke={ACCENT} d="M18.2 3.6a6.5 6.5 0 0 1 1.9 4.4M16.6 5.3a4 4 0 0 1 1.1 2.6" />
  </>
);

export const AnomaliesIcon = moduleIcon(
  "AnomaliesIcon",
  <>
    <path d="M2.5 15.5l3-2 3 1.5 2.5-1L13 5l2 12 2-4 4.5 1" />
    <rect stroke={ACCENT} x="10.6" y="3" width="6.6" height="17.5" rx="1.5" strokeDasharray="2.2 2" />
  </>
);

export const ForecastIcon = moduleIcon(
  "ForecastIcon",
  <>
    <path d="M2.5 17l3.5-3.5 3 1.5 3-4.5" />
    <path d="M12 3.5v17" strokeDasharray="1.5 2.5" opacity="0.55" />
    <path fill={ACCENT} stroke="none" d="M12 10.5L21.5 5v11z" opacity="0.28" />
    <path stroke={ACCENT} d="M12 10.5L21.5 9" strokeDasharray="2 2" />
    <circle fill="currentColor" stroke="none" cx="12" cy="10.5" r="1.4" />
  </>
);

export const ScenariosIcon = moduleIcon(
  "ScenariosIcon",
  <>
    <path d="M2.5 12H8" />
    <path d="M8 12c4 0 3.5-6 7.5-6h4" />
    <path stroke={ACCENT} d="M8 12c4 0 3.5 6 7.5 6h4" />
    <circle fill="currentColor" stroke="none" cx="8" cy="12" r="1.5" />
    <circle fill="currentColor" stroke="none" cx="20" cy="6" r="1.3" />
    <circle fill={ACCENT} stroke="none" cx="20" cy="18" r="1.5" />
  </>
);

export const ShutdownsIcon = moduleIcon(
  "ShutdownsIcon",
  <>
    <path d="M2 12h4.5M17.5 12H22M12 12V5.5M9 5.5h6" />
    <path fill={ACCENT} stroke="none" d="M6.5 8.2L12 12l-5.5 3.8zM17.5 8.2L12 12l5.5 3.8z" />
    <path stroke={ACCENT} d="M6.5 8.2L12 12l-5.5 3.8zM17.5 8.2L12 12l5.5 3.8z" />
    <path d="M4 19.5h16" strokeDasharray="2 2" opacity="0.55" />
  </>
);

/** A pump on its line, cut by a break. */
export const ContingencyIcon = moduleIcon(
  "ContingencyIcon",
  <>
    <path d="M2 14h3M19 14h3M12 7V3.5h7.5" />
    <circle cx="12" cy="14" r="7" />
    <path fill={ACCENT} stroke={ACCENT} d="M13.2 9.5l-3.8 5.2h2.6l-1.2 3.8 4-5.4h-2.7z" />
  </>
);

export const RemoteControlIcon = moduleIcon(
  "RemoteControlIcon",
  <>
    <path d="M2 14h4.5M17.5 14H22M12 14V9" />
    <path d="M6.5 10.5L12 14l-5.5 3.5zM17.5 10.5L12 14l5.5 3.5z" />
    <rect stroke={ACCENT} x="9" y="4" width="6" height="5" rx="1.2" />
    <path stroke={ACCENT} d="M17.5 3a3.5 3.5 0 0 1 2 2.5" />
  </>
);

export const VisitsIcon = moduleIcon(
  "VisitsIcon",
  <>
    <path d="M4 19.5c4 0 3-6.5 7.5-6.5 2.4 0 3.4-1.4 4-2.8" strokeDasharray="2.2 2.2" />
    <circle fill="currentColor" stroke="none" cx="4" cy="19.5" r="1.4" />
    <circle fill="currentColor" stroke="none" cx="11.5" cy="13" r="1.3" />
    <path stroke={ACCENT} d="M18 2.8a3.6 3.6 0 0 1 3.6 3.6c0 2.6-3.6 5.9-3.6 5.9s-3.6-3.3-3.6-5.9A3.6 3.6 0 0 1 18 2.8z" />
    <circle fill={ACCENT} stroke="none" cx="18" cy="6.4" r="1.1" />
  </>
);

export const FieldWorkIcon = moduleIcon(
  "FieldWorkIcon",
  <>
    <path d="M9 6.5a3 3 0 0 1 6 0M8 6.5h8M9 6.5V18M15 6.5V18M7 18h10v2.5H7zM12 2.5v1" />
    <rect stroke={ACCENT} x="4.5" y="9.5" width="4.5" height="3.5" rx="1" />
    <rect stroke={ACCENT} x="15" y="9.5" width="4.5" height="3.5" rx="1" />
  </>
);

export const CalibrationIcon = moduleIcon(
  "CalibrationIcon",
  <>
    <path d="M3.5 3.5v17h17" opacity="0.6" />
    <path d="M6 17.5L19.5 6" />
    <circle fill={ACCENT} stroke="none" cx="8" cy="14.2" r="1.3" />
    <circle fill={ACCENT} stroke="none" cx="10.8" cy="13.4" r="1.3" />
    <circle fill={ACCENT} stroke="none" cx="13" cy="10.2" r="1.3" />
    <circle fill={ACCENT} stroke="none" cx="16" cy="9.4" r="1.3" />
    <circle fill={ACCENT} stroke="none" cx="18.3" cy="6" r="1.3" />
  </>
);

export const AuditIcon = moduleIcon(
  "AuditIcon",
  <>
    <path d="M3.5 6L8.5 3.5M8.5 3.5L10 9M3.5 6l1 7" />
    <circle fill="currentColor" stroke="none" cx="3.5" cy="6" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="8.5" cy="3.5" r="1.3" />
    <circle fill="currentColor" stroke="none" cx="4.5" cy="13" r="1.3" />
    <circle stroke={ACCENT} cx="14.5" cy="13.5" r="4.8" />
    <path stroke={ACCENT} d="M18 17l3.5 3.5" />
    <circle fill="currentColor" stroke="none" cx="14.5" cy="13.5" r="1.4" />
  </>
);

export const WaterBalanceIcon = moduleIcon(
  "WaterBalanceIcon",
  <>
    <path d="M2.5 12H8" strokeWidth="4.5" />
    <path d="M8 10.8c5 0 5.5-4.3 13.5-4.3" strokeWidth="3" />
    <path stroke={ACCENT} d="M8 13.6c5 0 5.5 4 13.5 4" strokeWidth="1.6" />
  </>
);

export const WaterQualityIcon = moduleIcon(
  "WaterQualityIcon",
  <>
    <path d="M12 2.8S5 10.3 5 14.6a7 7 0 0 0 14 0C19 10.3 12 2.8 12 2.8z" />
    <path stroke={ACCENT} d="M10.2 15.6l3.6-2M13.8 13.6v3.9" />
    <circle fill={ACCENT} stroke="none" cx="10" cy="15.7" r="1.4" />
    <circle fill={ACCENT} stroke="none" cx="13.9" cy="13.4" r="1.2" />
    <circle fill={ACCENT} stroke="none" cx="13.9" cy="17.6" r="1" />
  </>
);

export const ReportsIcon = moduleIcon(
  "ReportsIcon",
  <>
    <path d="M5.5 2.8h8.5l4.5 4.5V12M14 2.8v4.5h4.5M5.5 2.8v18.4h7" />
    <path d="M8.5 17v-3M11 17v-5.5M13.5 17V14"  />
    <circle stroke={ACCENT} cx="17.5" cy="18" r="3.4" />
    <path stroke={ACCENT} d="M16 18l1 1 1.8-2" />
  </>
);

export const SignatureIcon = moduleIcon(
  "SignatureIcon",
  <>
    <path d="M3 17.5c1.5-3.5 3-3.5 3.5 0 .6-2.3 2-2.6 3-.8.6 1 1.6.9 2.5-.2" />
    <path d="M3 21h13" opacity="0.5" />
    <path stroke={ACCENT} d="M13 15.5l1-3.4 6.4-6.4a1.7 1.7 0 0 1 2.4 2.4l-6.4 6.4z" />
  </>
);

export const UsersIcon = moduleIcon(
  "UsersIcon",
  <>
    <circle cx="9" cy="11" r="3.2" />
    <path d="M3.2 20.5a5.8 5.8 0 0 1 11.6 0" />
    <path stroke={ACCENT} d="M5.2 8.6a3.8 3.8 0 0 1 7.6 0M4.4 8.6h9.2" />
    <circle cx="16.8" cy="9.5" r="2.4" opacity="0.6" />
    <path d="M16 14.3a4.6 4.6 0 0 1 5.2 4.5" opacity="0.6" />
  </>
);

export const AccessIcon = moduleIcon(
  "AccessIcon",
  <>
    <path d="M12 2.8l7.2 3v5.4c0 4.8-3.1 8.4-7.2 9.9-4.1-1.5-7.2-5.1-7.2-9.9V5.8z" />
    <circle stroke={ACCENT} cx="12" cy="10.5" r="2.1" />
    <path stroke={ACCENT} d="M12 12.6v3.4" />
  </>
);

export const ToolsIcon = moduleIcon(
  "ToolsIcon",
  <>
    <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3-3a5.5 5.5 0 0 1-7.4 7.4l-6.6 6.6a2 2 0 0 1-2.8-2.8l6.6-6.6a5.5 5.5 0 0 1 7.4-7.4z" />
    <circle stroke={ACCENT} cx="6.2" cy="17.8" r="1.4" />
  </>
);
