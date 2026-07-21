// App principal del HMI SCADA — tema OS-match: oscuro/claro automático (R12)
// Lazy loading por feature (R8): STUMPY y N-HiTS se cargan bajo demanda
// SCADAShell como layout fullscreen principal

import { lazy, Suspense } from 'react';
import { ThemeProvider } from 'next-themes';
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

// Fallback de carga para módulos lazy-loaded
function LazyFallback({ module }: { module: string }) {
  return (
    <div
      className="flex items-center justify-center h-full text-gray-500 text-sm"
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
  if (window.location.pathname === '/login') {
    return (
      <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
        <Login />
      </ThemeProvider>
    );
  }

  return (
    <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
      <SCADAShell>
        <PageContent />
      </SCADAShell>
    </ThemeProvider>
  );
}
