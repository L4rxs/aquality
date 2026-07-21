// Navegación lateral SCADA — overlay flotante minimalista
import { useUIStore } from '@/store/uiStore';
import type { ActivePage } from '@/store/uiStore';
import { FloatingPanel } from '@/components/scada/FloatingPanel';
import { Map, Activity, Settings2, SlidersHorizontal, ChevronRight, ChevronLeft } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';

interface NavItem {
  id: ActivePage;
  label: string;
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'mapa', label: 'Mapa', icon: <Map size={20} /> },
  { id: 'stumpy', label: 'STUMPY', icon: <Activity size={20} /> },
  { id: 'escenarios', label: 'Escenarios', icon: <Settings2 size={20} /> },
  { id: 'telecontrol', label: 'Telecontrol', icon: <SlidersHorizontal size={20} /> },
];

export function SideNavigation() {
  const sidebarOpen = useUIStore((s) => s.sidebarOpen);
  const toggleSidebar = useUIStore((s) => s.toggleSidebar);
  const activePage = useUIStore((s) => s.activePage);
  const setActivePage = useUIStore((s) => s.setActivePage);

  return (
    <FloatingPanel 
      className={cn(
        "fixed top-4 left-4 bottom-4 flex flex-col z-50 transition-all duration-300 pointer-events-auto",
        sidebarOpen ? "w-64" : "w-16"
      )}
    >
      {/* Header/Logo */}
      <div className="flex items-center gap-3 p-4 border-b border-border-subtle h-[60px] flex-shrink-0">
        <div className="flex-shrink-0 w-8 h-8 rounded-full border-2 border-cyan-500 flex items-center justify-center">
          <div className="w-2 h-2 rounded-full bg-cyan-500" />
        </div>
        {sidebarOpen && (
          <span className="font-bold text-lg text-text-primary whitespace-nowrap overflow-hidden">
            BlueMetrics
          </span>
        )}
      </div>

      {/* Nav Items */}
      <div className="flex flex-col gap-2 p-2 flex-1 overflow-y-auto overflow-x-hidden">
        {NAV_ITEMS.map((item) => {
          const isActive = activePage === item.id;
          
          const content = (
            <button
              onClick={() => setActivePage(item.id)}
              className={cn(
                "flex items-center gap-3 w-full p-2.5 rounded-md transition-all duration-200 outline-none",
                isActive 
                  ? "bg-cyan-500/10 text-cyan-500 font-semibold" 
                  : "text-text-secondary hover:text-text-primary hover:bg-white/5"
              )}
            >
              <div className="flex-shrink-0 flex items-center justify-center w-6">
                {item.icon}
              </div>
              {sidebarOpen && (
                <span className="whitespace-nowrap">{item.label}</span>
              )}
            </button>
          );

          if (!sidebarOpen) {
            return (
              <Tooltip key={item.id}>
                <TooltipTrigger>{content}</TooltipTrigger>
                <TooltipContent side="right" sideOffset={10}>
                  {item.label}
                </TooltipContent>
              </Tooltip>
            );
          }
          
          return <div key={item.id}>{content}</div>;
        })}
      </div>

      {/* Toggle Button */}
      <button
        onClick={toggleSidebar}
        className="p-4 border-t border-border-subtle flex items-center justify-center text-text-muted hover:text-text-primary transition-colors flex-shrink-0"
      >
        {sidebarOpen ? <ChevronLeft size={20} /> : <ChevronRight size={20} />}
      </button>
    </FloatingPanel>
  );
}
