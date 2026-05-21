import { Outlet, useLocation, Link } from 'react-router-dom';
import { useUIStore } from '@/core/state/uiStore';
import {
  LayoutDashboard,
  FlaskConical,
  Brain,
  Settings,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

export function AppLayout() {
  const location = useLocation();
  const { isSidebarCollapsed, toggleSidebar } = useUIStore();

  const isHub = location.pathname === '/dashboard' || location.pathname === '/';

  const navItems = [
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/escenarios', label: 'Escenarios', icon: FlaskConical },
    { path: '/inteligencia', label: 'Inteligencia', icon: Brain },
    { path: '/calibracion', label: 'Calibración', icon: Settings },
    { path: '/operaciones', label: 'Operaciones', icon: AlertCircle },
  ];

  return (
    <div className="flex h-screen w-full overflow-hidden">
      {/* Sidebar */}
      <aside
        className={cn(
          'flex flex-col border-r border-border bg-card transition-all duration-300',
          isSidebarCollapsed ? 'w-16' : 'w-64'
        )}
      >
        {/* Logo */}
        <div className="flex h-16 items-center justify-between border-b border-border px-4">
          {!isSidebarCollapsed && (
            <h1 className="text-xl font-bold text-foreground">BlueMetrics</h1>
          )}
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleSidebar}
            className="ml-auto"
          >
            {isSidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </Button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 space-y-1 p-2">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = location.pathname === item.path;

            return (
              <Link
                key={item.path}
                to={item.path}
                className={cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
              >
                <Icon className="h-5 w-5 flex-shrink-0" />
                {!isSidebarCollapsed && <span>{item.label}</span>}
              </Link>
            );
          })}
        </nav>
      </aside>

      {/* Main Content */}
      <main
        className={cn(
          'flex-1 overflow-auto',
          isHub ? 'bg-background/50' : 'bg-background'
        )}
      >
        <Outlet />
      </main>
    </div>
  );
}
