// App principal del HMI SCADA — tema OS-match: oscuro/claro automático (R12)
// Lazy loading por feature (R8): STUMPY y N-HiTS se cargan bajo demanda
// SCADAShell como layout fullscreen principal

import { useState, useEffect, lazy, Suspense } from 'react';
import { ThemeProvider } from '@itwin/itwinui-react';
import { SCADAShell } from '@/components/layout/SCADAShell';
import { HydraulicMap } from '@/features/mapa/HydraulicMap';
import { PropertiesPanel } from '@/features/mapa/PropertiesPanel';
import { useUIStore } from '@/store/uiStore';

// Lazy loading de features Sprint 2-3 (R8 — code splitting por módulo)
const AnomalyDashboard = lazy(() =>
  import('@/features/stumpy/AnomalyDashboard').then((m) => ({
    default: m.AnomalyDashboard,
  }))
);

const ScenarioBuilder = lazy(() =>
  import('@/features/escenarios/ScenarioBuilder').then((m) => ({
    default: m.ScenarioBuilder,
  }))
);

const ControlPanel = lazy(() =>
  import('@/features/telecontrol/ControlPanel').then((m) => ({
    default: m.ControlPanel,
  }))
);

// Hook para detectar la preferencia de tema del sistema operativo (R12)
function useSystemTheme(): 'dark' | 'light' {
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  );

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const handler = (e: MediaQueryListEvent) => setTheme(e.matches ? 'dark' : 'light');
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  return theme;
}

// Fallback de carga para módulos lazy-loaded
function LazyFallback({ module }: { module: string }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100%',
        color: 'var(--scada-text-muted)',
        fontSize: 13,
      }}
    >
      Cargando {module}...
    </div>
  );
}
import { Login } from '@/features/auth/Login';

// Renderiza el contenido según la página activa
function PageContent() {
  // Simple router check for /login
  if (window.location.pathname === '/login') {
    return <Login />;
  }

  const activePage = useUIStore((s) => s.activePage);

  switch (activePage) {
    case 'mapa':
      return (
        <>
          <HydraulicMap />
          <PropertiesPanel />
        </>
      );
    case 'stumpy':
      return (
        <Suspense fallback={<LazyFallback module="STUMPY" />}>
          <AnomalyDashboard />
        </Suspense>
      );
    case 'escenarios':
      return (
        <Suspense fallback={<LazyFallback module="Escenarios" />}>
          <ScenarioBuilder />
        </Suspense>
      );
    case 'telecontrol':
      return (
        <Suspense fallback={<LazyFallback module="Telecontrol SCADA" />}>
          <ControlPanel />
        </Suspense>
      );
    default:
      return <HydraulicMap />;
  }
}

export default function App() {
  const theme = useSystemTheme();

  if (window.location.pathname === '/login') {
    return (
      <ThemeProvider theme={theme}>
        <Login />
      </ThemeProvider>
    );
  }

  return (
    <ThemeProvider theme={theme}>
      <SCADAShell>
        <PageContent />
      </SCADAShell>
    </ThemeProvider>
  );
}
