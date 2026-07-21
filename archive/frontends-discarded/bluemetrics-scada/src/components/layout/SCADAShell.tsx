// Shell principal del HMI SCADA — layout fullscreen tipo cockpit (R13)
// Grid CSS: [sidebar] [main-content] con TopBar fijo
// El shell ocupa 100% del viewport sin scroll

import { useUIStore } from '@/store/uiStore';
import { SideNavigation } from './SideNavigation';
import { TopBar } from './TopBar';
import type { ReactNode } from 'react';

interface SCADAShellProps {
  children: ReactNode;
}

export function SCADAShell({ children }: SCADAShellProps) {
  const sidebarOpen = useUIStore((s) => s.sidebarOpen);

  return (
    <div style={shellStyle}>
      {/* Navegación lateral colapsable */}
      <SideNavigation />

      {/* Área principal: TopBar + contenido */}
      <div
        style={{
          ...mainAreaStyle,
          marginLeft: sidebarOpen
            ? 'var(--scada-sidebar-expanded)'
            : 'var(--scada-sidebar-collapsed)',
          transition: 'margin-left var(--scada-transition-normal)',
        }}
      >
        <TopBar />

        {/* Contenido principal (mapa, dashboard, etc.) */}
        <main style={contentStyle}>{children}</main>
      </div>
    </div>
  );
}

// ── Estilos inline (sin CSS-in-JS externo, vanilla CSS approach) ────────

const shellStyle: React.CSSProperties = {
  width: '100vw',
  height: '100vh',
  overflow: 'hidden',
  display: 'flex',
  position: 'relative',
  backgroundColor: 'var(--scada-bg-primary)',
};

const mainAreaStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  flex: 1,
  height: '100vh',
  overflow: 'hidden',
};

const contentStyle: React.CSSProperties = {
  flex: 1,
  overflow: 'hidden',
  position: 'relative',
};
