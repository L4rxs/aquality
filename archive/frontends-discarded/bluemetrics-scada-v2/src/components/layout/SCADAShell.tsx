// Shell principal del HMI SCADA — layout fullscreen tipo cockpit (R13)
// El shell ocupa 100% del viewport sin scroll. El contenido (mapa) es fondo.

import { useEffect } from 'react';
import { SideNavigation } from './SideNavigation';
import { TopBar } from './TopBar';
import type { ReactNode } from 'react';

interface SCADAShellProps {
  children: ReactNode;
}

export function SCADAShell({ children }: SCADAShellProps) {
  useEffect(() => {
    document.documentElement.classList.add('scada-theme');
    return () => document.documentElement.classList.remove('scada-theme');
  }, []);

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-bg-base text-text-primary">
      {/* Contenido principal (mapa) de fondo a pantalla completa */}
      <main className="absolute inset-0 z-0">{children}</main>

      {/* Interfaz sobrepuesta */}
      <div className="absolute inset-0 z-10 pointer-events-none flex flex-col">
        {/* TopBar en la parte superior */}
        <div className="pointer-events-auto">
          <TopBar />
        </div>

        {/* Sidebar + Resto de espacio */}
        <div className="flex flex-1 relative overflow-hidden pointer-events-none">
          <div className="pointer-events-auto">
            <SideNavigation />
          </div>
          {/* El resto del espacio queda vacío para que el mapa reciba eventos (pointer-events-none heredado) */}
        </div>
      </div>
    </div>
  );
}
