# Sub-Workflow 8.5a — Scaffold + Routing + Layout + Stores (Tailwind v4)

**Trigger:** `/run-8.5a`
**Rol:** Frontend Architect (ver `.agents/personas/frontend-architect.md`)
**Dependencias:** STEP 0 y STEP 1 del workflow maestro completados.

---

## 🎯 Objetivo

Construir la base del frontend React 18 + Vite + TypeScript Strict con arquitectura feature-based, routing Hub & Spoke, estado desacoplado (Zustand para UI, TanStack Query para API), y **Tailwind CSS v4 + shadcn/ui 2026** (colores OKLCH, configuración en CSS nativo con `@theme`).

---

## 📋 Tareas Secuenciales

### **TAREA 1 — Scaffold Vite + React + TypeScript**

**Comando:**
```bash
cd frontend
npm create vite@latest bluemetrics-web -- --template react-ts
cd bluemetrics-web
```

**Validación:**
```bash
ls -la src/
# Debe mostrar: App.tsx, main.tsx, index.css, vite-env.d.ts
```

---

### **TAREA 2 — Instalar Dependencias Core**

**Comando:**
```powershell
# Dependencias de producción
npm install `
  zustand `
  react-router-dom `
  lucide-react `
  recharts `
  axios `
  @tanstack/react-query `
  class-variance-authority `
  clsx `
  tailwind-merge

# Dependencias de desarrollo (Tailwind v4 usa @tailwindcss/vite)
npm install -D `
  tailwindcss `
  @tailwindcss/vite `
  @types/node `
  @types/react-router-dom `
  @vitejs/plugin-react
```

**Validación:**
```powershell
npm list zustand react-router-dom recharts axios @tanstack/react-query @types/node @vitejs/plugin-react tailwindcss @tailwindcss/vite
# Debe mostrar versiones instaladas sin errores
```

---

### **TAREA 3 — Configurar Tailwind v4 + shadcn/ui**

> ⚠️ **IMPORTANTE:** Tailwind v4 elimina `tailwind.config.js` y `postcss.config.js`. Todo se configura en CSS con `@theme`.

#### 3.1 Configurar `vite.config.ts`

```typescript
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
});
```

#### 3.2 Actualizar `src/index.css` con Tailwind v4 + OKLCH

```css
@import "tailwindcss";

@theme {
  --color-background: oklch(1 0 0);
  --color-foreground: oklch(0.145 0.017 285.82);
  --color-card: oklch(1 0 0);
  --color-card-foreground: oklch(0.145 0.017 285.82);
  --color-popover: oklch(1 0 0);
  --color-popover-foreground: oklch(0.145 0.017 285.82);
  --color-primary: oklch(0.55 0.22 262.88);
  --color-primary-foreground: oklch(0.985 0.002 285.82);
  --color-secondary: oklch(0.965 0.003 285.82);
  --color-secondary-foreground: oklch(0.205 0.017 285.82);
  --color-muted: oklch(0.965 0.003 285.82);
  --color-muted-foreground: oklch(0.556 0.017 285.82);
  --color-accent: oklch(0.965 0.003 285.82);
  --color-accent-foreground: oklch(0.205 0.017 285.82);
  --color-destructive: oklch(0.577 0.245 27.33);
  --color-destructive-foreground: oklch(0.985 0.002 285.82);
  --color-border: oklch(0.922 0.004 285.82);
  --color-input: oklch(0.922 0.004 285.82);
  --color-ring: oklch(0.55 0.22 262.88);
  --radius: 0.625rem;
}

@layer base {
  * {
    @apply border-border;
  }
  body {
    @apply bg-background text-foreground;
  }
}
```

#### 3.3 Inicializar shadcn/ui (v4 nativo)

```powershell
npx shadcn@latest init -y --defaults
# Esto detecta Tailwind v4 automáticamente y genera:
# - components.json con v4 flag
# - Componentes usando data-slot
# - OKLCH colors por defecto

# Añadir componentes shadcn necesarios
npx shadcn@latest add button card dialog table input separator tooltip
```

**Validación:**
```powershell
npm run dev
# Debe levantar sin errores. Abrir http://localhost:5173 y verificar que Tailwind aplica estilos.
```

---

### **TAREA 4 — Crear Estructura Feature-Based**

**Comando (PowerShell):**
```powershell
New-Item -ItemType Directory -Force -Path src/core/map, src/core/engine, src/core/state
New-Item -ItemType Directory -Force -Path src/features/dashboard, src/features/escenarios, src/features/inteligencia, src/features/calibracion, src/features/operaciones
New-Item -ItemType Directory -Force -Path src/lib/api/hooks, src/lib/types, src/lib/utils
New-Item -ItemType Directory -Force -Path src/components/layout
```

**Estructura final:**
```
src/
├── core/
│   ├── map/          # Mapbox adapter, layers, styles
│   ├── engine/       # SimulationEngine (backend + WASM stub)
│   └── state/        # Zustand stores (uiStore, simStore, mapStore)
├── features/
│   ├── dashboard/    # Hub: Mapa + KPIs flotantes
│   ├── escenarios/   # Spoke: Editor what-if
│   ├── inteligencia/ # Spoke: N-HiTS + STUMPY
│   ├── calibracion/  # Spoke: CSV upload + historial
│   └── operaciones/  # Spoke: Alertas + cuadrillas
├── lib/
│   ├── api/          # Axios client, TanStack Query hooks
│   │   └── hooks/    # useKpis, useEscenarios, useInteligencia, etc.
│   ├── types/        # TypeScript interfaces (hydraulic.ts)
│   └── utils/        # Helpers (cn, formatters)
├── components/
│   └── layout/       # AppLayout, Sidebar, Header
└── App.tsx / main.tsx
```

---

### **TAREA 5 — Crear `src/core/state/uiStore.ts`**

**Código completo:**
```typescript
import { create } from 'zustand';
import { persist } from 'zustand/middleware';

interface UIState {
  isSidebarCollapsed: boolean;
  theme: 'light' | 'dark';
  currentMunicipioId: number | null;
  toggleSidebar: () => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setTheme: (theme: 'light' | 'dark') => void;
  setCurrentMunicipio: (id: number | null) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      isSidebarCollapsed: false,
      theme: 'dark',
      currentMunicipioId: null,

      toggleSidebar: () =>
        set((state) => ({ isSidebarCollapsed: !state.isSidebarCollapsed })),

      setSidebarCollapsed: (collapsed) => set({ isSidebarCollapsed: collapsed }),

      setTheme: (theme) => set({ theme }),

      setCurrentMunicipio: (id) => set({ currentMunicipioId: id }),
    }),
    {
      name: 'bluemetrics-ui-storage',
      partialize: (state) => ({
        isSidebarCollapsed: state.isSidebarCollapsed,
        theme: state.theme,
        currentMunicipioId: state.currentMunicipioId,
      }),
    }
  )
);
```

---

### **TAREA 6 — Crear `src/components/layout/AppLayout.tsx`**

**Código completo:**
```typescript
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
```

---

### **TAREA 7 — Configurar `src/App.tsx`**

**Código completo:**
```typescript
import { createBrowserRouter, RouterProvider } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppLayout } from '@/components/layout/AppLayout';
import { DashboardView } from '@/features/dashboard/DashboardView';
import { EscenariosView } from '@/features/escenarios/EscenariosView';
import { InteligenciaView } from '@/features/inteligencia/InteligenciaView';
import { CalibracionView } from '@/features/calibracion/CalibracionView';
import { OperacionesView } from '@/features/operaciones/OperacionesView';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 2,
      refetchOnWindowFocus: false,
    },
  },
});

const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <DashboardView /> },
      { path: 'dashboard', element: <DashboardView /> },
      { path: 'escenarios', element: <EscenariosView /> },
      { path: 'inteligencia', element: <InteligenciaView /> },
      { path: 'calibracion', element: <CalibracionView /> },
      { path: 'operaciones', element: <OperacionesView /> },
    ],
  },
]);

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

export default App;
```

---

### **TAREA 8 — Crear Vistas Placeholder**

**Crear `src/features/dashboard/DashboardView.tsx`:**
```typescript
export function DashboardView() {
  return (
    <div className="flex h-full items-center justify-center">
      <div className="text-center">
        <h1 className="text-3xl font-bold text-foreground">Dashboard (Hub)</h1>
        <p className="mt-2 text-muted-foreground">
          Mapa inmersivo + KPIs flotantes — Implementación en /run-8.5b
        </p>
      </div>
    </div>
  );
}
```

**Crear `src/features/escenarios/EscenariosView.tsx`:**
```typescript
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';

export function EscenariosView() {
  return (
    <div className="container mx-auto p-6">
      <Card>
        <CardHeader><CardTitle>Escenarios What-If (Spoke)</CardTitle></CardHeader>
        <CardContent>
          <p className="text-muted-foreground">Módulo en construcción — Fase 8.5c</p>
        </CardContent>
      </Card>
    </div>
  );
}
```

**Crear `src/features/inteligencia/InteligenciaView.tsx`:**
```typescript
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';

export function InteligenciaView() {
  return (
    <div className="container mx-auto p-6">
      <Card>
        <CardHeader><CardTitle>Inteligencia Predictiva (Spoke)</CardTitle></CardHeader>
        <CardContent>
          <p className="text-muted-foreground">Módulo en construcción — Fase 8.5c</p>
        </CardContent>
      </Card>
    </div>
  );
}
```

**Crear `src/features/calibracion/CalibracionView.tsx`:**
```typescript
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';

export function CalibracionView() {
  return (
    <div className="container mx-auto p-6">
      <Card>
        <CardHeader><CardTitle>Calibración Hidráulica (Spoke)</CardTitle></CardHeader>
        <CardContent>
          <p className="text-muted-foreground">Módulo en construcción — Fase 8.5c</p>
        </CardContent>
      </Card>
    </div>
  );
}
```

**Crear `src/features/operaciones/OperacionesView.tsx`:**
```typescript
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';

export function OperacionesView() {
  return (
    <div className="container mx-auto p-6">
      <Card>
        <CardHeader><CardTitle>Operaciones y Alertas (Spoke)</CardTitle></CardHeader>
        <CardContent>
          <p className="text-muted-foreground">Módulo en construcción — Fase 8.5c</p>
        </CardContent>
      </Card>
    </div>
  );
}
```

---

## ✅ Gate de Validación Final

**Comandos de verificación:**

1. **TypeScript strict:**
   ```bash
   npx tsc --noEmit
   # Debe retornar 0 errores
   ```

2. **Dev server:**
   ```bash
   npm run dev
   # Debe levantar en http://localhost:5173
   ```

3. **Navegación funcional:**
   - Abrir http://localhost:5173/dashboard → Sidebar colapsada, fondo transparente
   - Navegar a /escenarios → Sidebar expandida, fondo sólido
   - Navegar a /inteligencia, /calibracion, /operaciones → Todas cargan placeholder

4. **Zustand persist:**
   - Colapsar sidebar → Recargar página → Sidebar permanece colapsada (localStorage)

**Commit:**
```bash
git add -A
git commit -m "feat(fase8.5a): scaffold vite+react+ts, tailwind-v4, routing hub&spoke, zustand stores"
```

---

## 🎯 Entregables Completados

- ✅ Scaffold Vite + React + TypeScript Strict
- ✅ Dependencias core instaladas (zustand, react-router-dom, recharts, axios, @tanstack/react-query)
- ✅ **Tailwind CSS v4 + @tailwindcss/vite plugin** (sin tailwind.config.js ni postcss.config.js)
- ✅ **Colores OKLCH en src/index.css** (estándar 2026)
- ✅ shadcn/ui inicializado con detección automática de v4
- ✅ Estructura feature-based (`core/`, `features/`, `lib/`)
- ✅ Zustand store `uiStore.ts` con persistencia
- ✅ Router con `createBrowserRouter` (Hub + 4 Spokes)
- ✅ Layout dinámico (sidebar colapsa/expande según ruta)
- ✅ Vistas placeholder para todas las rutas
- ✅ `tsc --noEmit` → 0 errores
- ✅ Navegación funcional entre rutas

**Siguiente paso:** Ejecutar `/run-8.5b` para implementar Mapbox Hub + KPIs flotantes.