// Navegación lateral SCADA — colapsable con animación suave
// 4 módulos: Mapa, STUMPY, Escenarios, Telecontrol
// Iconos SVG inline para evitar dependencias adicionales de bundle

import { useUIStore } from '@/store/uiStore';
import type { ActivePage } from '@/store/uiStore';

// ── Iconos SVG inline (minimiza bundle, sin librería de iconos) ─────────

function MapIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" />
      <line x1="8" y1="2" x2="8" y2="18" />
      <line x1="16" y1="6" x2="16" y2="22" />
    </svg>
  );
}

function ChartIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  );
}

function ScenariosIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
    </svg>
  );
}

function ControlIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}

function CollapseIcon({ collapsed }: { collapsed: boolean }) {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{
        transform: collapsed ? 'rotate(180deg)' : 'rotate(0deg)',
        transition: 'transform var(--scada-transition-normal)',
      }}
    >
      <polyline points="15 18 9 12 15 6" />
    </svg>
  );
}

// ── Definición de items de navegación ────────────────────────────────────

interface NavItem {
  id: ActivePage;
  label: string;
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'mapa', label: 'Mapa', icon: <MapIcon /> },
  { id: 'stumpy', label: 'STUMPY', icon: <ChartIcon /> },
  { id: 'escenarios', label: 'Escenarios', icon: <ScenariosIcon /> },
  { id: 'telecontrol', label: 'Telecontrol', icon: <ControlIcon /> },
];

// ── Componente SideNavigation ───────────────────────────────────────────

export function SideNavigation() {
  const sidebarOpen = useUIStore((s) => s.sidebarOpen);
  const toggleSidebar = useUIStore((s) => s.toggleSidebar);
  const activePage = useUIStore((s) => s.activePage);
  const setActivePage = useUIStore((s) => s.setActivePage);

  return (
    <nav
      style={{
        ...sidebarStyle,
        width: sidebarOpen
          ? 'var(--scada-sidebar-expanded)'
          : 'var(--scada-sidebar-collapsed)',
      }}
    >
      {/* Logo / branding */}
      <div style={brandStyle}>
        <svg width="28" height="28" viewBox="0 0 48 48" fill="none">
          <circle cx="24" cy="24" r="22" stroke="var(--scada-accent)" strokeWidth="2" fill="none" />
          <path d="M16 30 Q24 10 32 30" stroke="var(--scada-accent)" strokeWidth="2.5" fill="none" strokeLinecap="round" />
          <circle cx="24" cy="20" r="3" fill="var(--scada-accent)" />
        </svg>
        {sidebarOpen && (
          <span style={brandTextStyle}>BM</span>
        )}
      </div>

      {/* Items de navegación */}
      <div style={navListStyle}>
        {NAV_ITEMS.map((item) => {
          const isActive = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActivePage(item.id)}
              style={{
                ...navItemStyle,
                backgroundColor: isActive
                  ? 'rgba(79, 195, 247, 0.12)'
                  : 'transparent',
                borderLeft: isActive
                  ? '3px solid var(--scada-accent)'
                  : '3px solid transparent',
                color: isActive
                  ? 'var(--scada-accent)'
                  : 'var(--scada-text-secondary)',
              }}
              title={item.label}
            >
              <span style={iconWrapperStyle}>{item.icon}</span>
              {sidebarOpen && (
                <span style={navLabelStyle}>{item.label}</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Botón de colapso */}
      <button
        onClick={toggleSidebar}
        style={collapseButtonStyle}
        title={sidebarOpen ? 'Colapsar sidebar' : 'Expandir sidebar'}
      >
        <CollapseIcon collapsed={!sidebarOpen} />
      </button>
    </nav>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const sidebarStyle: React.CSSProperties = {
  position: 'fixed',
  top: 0,
  left: 0,
  height: '100vh',
  backgroundColor: 'var(--scada-bg-secondary)',
  borderRight: '1px solid var(--scada-border)',
  display: 'flex',
  flexDirection: 'column',
  transition: 'width var(--scada-transition-normal)',
  overflow: 'hidden',
  zIndex: 'var(--scada-z-sidebar)' as unknown as number,
};

const brandStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 10,
  padding: '16px 14px',
  borderBottom: '1px solid var(--scada-border)',
  minHeight: 'var(--scada-topbar-height)',
};

const brandTextStyle: React.CSSProperties = {
  fontWeight: 700,
  fontSize: 16,
  color: 'var(--scada-text-primary)',
  letterSpacing: '-0.02em',
  whiteSpace: 'nowrap',
};

const navListStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 2,
  padding: '12px 0',
  flex: 1,
};

const navItemStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 12,
  padding: '10px 16px',
  border: 'none',
  background: 'none',
  cursor: 'pointer',
  fontSize: 13,
  fontFamily: 'var(--scada-font-family)',
  transition: 'all var(--scada-transition-fast)',
  whiteSpace: 'nowrap',
};

const iconWrapperStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  width: 24,
  height: 24,
  flexShrink: 0,
};

const navLabelStyle: React.CSSProperties = {
  fontWeight: 500,
};

const collapseButtonStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: '12px',
  border: 'none',
  borderTop: '1px solid var(--scada-border)',
  background: 'none',
  color: 'var(--scada-text-muted)',
  cursor: 'pointer',
  transition: 'color var(--scada-transition-fast)',
};
