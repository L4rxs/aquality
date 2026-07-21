import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useUIStore } from '@/core/state/uiStore';
import {
  LayoutDashboard,
  FlaskConical,
  Brain,
  Settings,
  AlertCircle,
  Droplet,
  Edit3,
  Bell,
  User
} from 'lucide-react';
import { Header, HeaderLogo, SideNavigation, SidenavButton, IconButton } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { isSidebarCollapsed, toggleSidebar } = useUIStore();

  const navItems = [
    { path: '/hub', label: 'Hub Gerencial', icon: <LayoutDashboard /> },
    { path: '/dashboard', label: 'Model View', icon: <Droplet /> },
    { path: '/escenarios', label: 'Escenarios', icon: <FlaskConical /> },
    { path: '/editor', label: 'Editor (Epanet)', icon: <Edit3 /> },
    { path: '/inteligencia', label: 'Inteligencia', icon: <Brain /> },
    { path: '/calibracion', label: 'Calibración', icon: <Settings /> },
    { path: '/operaciones', label: 'Operaciones', icon: <AlertCircle /> },
  ];

  // Vistas que ocupan toda la pantalla (mapas) no llevan PageLayout.Content padded
  // Las vistas con formularios/tablas llevan su propio PageLayout.Content padded internamente

  return (
    <>
      <PageLayout>
        <PageLayout.Header>
          <Header
            appLogo={
              <HeaderLogo logo={<Droplet size={24} />}>
                BlueMetrics
              </HeaderLogo>
            }
            actions={[
              <IconButton key="alerts" styleType="borderless" title="Alertas (0)">
                <Bell size={18} />
              </IconButton>,
              <IconButton key="user" styleType="borderless" title="Perfil de usuario">
                <User size={18} />
              </IconButton>
            ]}
          />
        </PageLayout.Header>

        <PageLayout.SideNavigation>
          <SideNavigation
            items={navItems.map((item) => (
              <SidenavButton
                key={item.path}
                startIcon={item.icon}
                isActive={location.pathname === item.path}
                onClick={() => navigate(item.path)}
                title={isSidebarCollapsed ? item.label : undefined}
              >
                {!isSidebarCollapsed && (
                  <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {item.label}
                  </span>
                )}
              </SidenavButton>
            ))}
            isExpanded={!isSidebarCollapsed}
            onExpanderClick={toggleSidebar}
            expanderPlacement="bottom"
          />
        </PageLayout.SideNavigation>

        {/* Cada vista hija decide si usa PageLayout.Content padded o no */}
        <Outlet />
      </PageLayout>
    </>
  );
}
