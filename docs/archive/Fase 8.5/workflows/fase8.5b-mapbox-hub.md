# Sub-Workflow 8.5b — Mapbox Hub + KPIs Flotantes + Glassmorphism

**Trigger:** `/run-8.5b`
**Rol:** Frontend GIS Specialist (ver `.agents/personas/frontend-architect.md`)
**Dependencias:** Sub-workflow 8.5a completado.

---

## 🎯 Objetivo

Implementar el Hub `/dashboard` con mapa inmersivo Mapbox GL JS v3 (estilo oscuro `dark-v11`), KPIs flotantes con efecto Glassmorphism, componentes shadcn/ui, y capas GeoJSON de la red hidráulica (nodos y tuberías) con data-driven styles por presión.

> 🎨 **NOTA:** Este workflow usa clases de Tailwind v4 (OKLCH colors). Las clases como `bg-background/80 backdrop-blur-md` funcionan igual que en v3, pero los colores base son OKLCH definidos en `src/index.css`.

---

## 📋 Tareas Secuenciales

### **TAREA 1 — Instalar Mapbox GL JS**

**Comando:**
```bash
npm install mapbox-gl
npm install -D @types/mapbox-gl @types/geojson
```

**Validación:**
```bash
npm list mapbox-gl @types/mapbox-gl @types/geojson
# Debe mostrar versiones instaladas
```

---

### **TAREA 2 — Configurar Variables de Entorno**

**Crear `.env` en raíz de `frontend/bluemetrics-web/`:**
```env
# Mapbox GL JS Token
VITE_MAPBOX_TOKEN=pk.eyJ1IjoiYmx1ZW1ldHJpY3MiLCJhIjoiY2xvN2p4eXpqMGQ3djJrcG9lNnR6YjV1YSJ9.REPLACE_WITH_YOUR_TOKEN

# Backend API
VITE_API_URL=http://localhost:8000
```

**Añadir `.env` a `.gitignore`:**
```bash
echo ".env" >> .gitignore
echo ".env.local" >> .gitignore
echo ".env.production" >> .gitignore
```

**Validación:**
```bash
cat .gitignore | grep .env
# Debe mostrar las 3 líneas añadidas
```

---

### **TAREA 3 — Crear `src/core/map/MapContainer.tsx`**

**Código completo:**
```typescript
import { useEffect, useRef } from 'react';
import mapboxgl from 'mapbox-gl';
import 'mapbox-gl/dist/mapbox-gl.css';

interface MapContainerProps {
  center?: [number, number];
  zoom?: number;
  onMapLoad?: (map: mapboxgl.Map) => void;
}

export function MapContainer({
  center = [-75.80, 8.89], // Cereté, Córdoba
  zoom = 13,
  onMapLoad,
}: MapContainerProps) {
  const mapContainer = useRef<HTMLDivElement>(null);
  const map = useRef<mapboxgl.Map | null>(null);

  useEffect(() => {
    if (!mapContainer.current || map.current) return;

    const token = import.meta.env.VITE_MAPBOX_TOKEN;
    if (!token || token.includes('REPLACE_WITH_YOUR_TOKEN')) {
      console.error('Mapbox token no configurado en .env');
      return;
    }

    mapboxgl.accessToken = token;

    map.current = new mapboxgl.Map({
      container: mapContainer.current,
      style: 'mapbox://styles/mapbox/dark-v11',
      center,
      zoom,
      attributionControl: false,
    });

    map.current.addControl(new mapboxgl.NavigationControl(), 'top-right');
    map.current.addControl(new mapboxgl.ScaleControl(), 'bottom-left');

    map.current.on('load', () => {
      if (map.current && onMapLoad) {
        onMapLoad(map.current);
      }
    });

    return () => {
      map.current?.remove();
      map.current = null;
    };
  }, [center, zoom, onMapLoad]);

  return (
    <div
      ref={mapContainer}
      className="absolute inset-0 w-full h-full"
      style={{ minHeight: '400px' }}
    />
  );
}
```

---

### **TAREA 4 — Crear `src/features/dashboard/KpiPanel.tsx`**

**Código completo:**
```typescript
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/utils';

interface KpiPanelProps {
  title: string;
  value: string | number;
  unit?: string;
  icon: LucideIcon;
  trend?: {
    value: number;
    isPositive: boolean;
  };
  className?: string;
}

export function KpiPanel({
  title,
  value,
  unit,
  icon: Icon,
  trend,
  className,
}: KpiPanelProps) {
  return (
    <Card
      className={cn(
        'bg-background/80 backdrop-blur-md border-white/10 shadow-2xl',
        className
      )}
    >
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          {title}
        </CardTitle>
        <Icon className="h-4 w-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-bold text-foreground">
          {value}
          {unit && <span className="text-sm text-muted-foreground ml-1">{unit}</span>}
        </div>
        {trend && (
          <p
            className={cn(
              'text-xs mt-1',
              trend.isPositive ? 'text-green-500' : 'text-red-500'
            )}
          >
            {trend.isPositive ? '↑' : '↓'} {Math.abs(trend.value)}% vs ayer
          </p>
        )}
      </CardContent>
    </Card>
  );
}
```

---

### **TAREA 5 — Crear Hook `src/lib/api/hooks/useRedHidraulica.ts`**

**Código completo:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { FeatureCollection } from 'geojson';

export function useNodos() {
  return useQuery<FeatureCollection>({
    queryKey: ['red', 'nodos'],
    queryFn: async () => {
      const response = await apiClient.get<FeatureCollection>('/red/nodos');
      return response.data;
    },
    staleTime: 300_000, // 5 minutos (la red no cambia frecuentemente)
  });
}

export function useTuberias() {
  return useQuery<FeatureCollection>({
    queryKey: ['red', 'tuberias'],
    queryFn: async () => {
      const response = await apiClient.get<FeatureCollection>('/red/tuberias');
      return response.data;
    },
    staleTime: 300_000,
  });
}
```

---

### **TAREA 6 — Añadir Utilidad `cn`**

**Crear `src/lib/utils.ts`:**
```typescript
import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

---

### **TAREA 7 — Actualizar `src/features/dashboard/DashboardView.tsx`**

**Código completo con mapa + KPIs + capas GeoJSON:**
```typescript
import { MapContainer } from '@/core/map/MapContainer';
import { KpiPanel } from './KpiPanel';
import { Droplet, Activity, AlertTriangle, TrendingUp } from 'lucide-react';
import { useKpis } from '@/lib/api/hooks/useKpis';
import { useNodos, useTuberias } from '@/lib/api/hooks/useRedHidraulica';
import mapboxgl from 'mapbox-gl';
import type { Feature } from 'geojson';

interface NodeProperties {
  id: string;
  tipo: string;
  pressure_mca?: number;
  demanda_base?: number;
}

export function DashboardView() {
  const { data: kpis, isLoading: kpisLoading, error: kpisError } = useKpis();
  const { data: nodos } = useNodos();
  const { data: tuberias } = useTuberias();

  const handleMapLoad = (map: mapboxgl.Map) => {
    console.log('Mapa cargado:', map);

    // Añadir capa de tuberías (líneas)
    if (tuberias) {
      if (!map.getSource('tuberias-source')) {
        map.addSource('tuberias-source', {
          type: 'geojson',
          data: tuberias,
        });

        map.addLayer({
          id: 'tuberias-layer',
          type: 'line',
          source: 'tuberias-source',
          paint: {
            'line-color': '#3b82f6',
            'line-width': 2,
            'line-opacity': 0.8,
          },
        });
      } else {
        (map.getSource('tuberias-source') as mapboxgl.GeoJSONSource).setData(tuberias);
      }
    }

    // Añadir capa de nodos (círculos con data-driven color por presión)
    if (nodos) {
      if (!map.getSource('nodos-source')) {
        map.addSource('nodos-source', {
          type: 'geojson',
          data: nodos,
        });

        map.addLayer({
          id: 'nodos-layer',
          type: 'circle',
          source: 'nodos-source',
          paint: {
            'circle-radius': 6,
            'circle-color': [
              'interpolate',
              ['linear'],
              ['coalesce', ['get', 'pressure_mca'], 0],
              0, '#ef4444',    // Rojo: < 10 mca
              10, '#f59e0b',   // Amarillo: 10-20 mca
              20, '#10b981',   // Verde: 20-30 mca
              30, '#3b82f6',   // Azul: > 30 mca
            ],
            'circle-stroke-width': 2,
            'circle-stroke-color': '#ffffff',
          },
        });

        // Popup al hacer clic en nodo
        map.on('click', 'nodos-layer', (e) => {
          if (e.features && e.features.length > 0) {
            const feature = e.features[0] as Feature<GeoJSON.Geometry, NodeProperties>;
            const geometry = feature.geometry;
            if (geometry.type === 'Point') {
              const coordinates = geometry.coordinates.slice() as [number, number];
              const props = feature.properties;

              new mapboxgl.Popup()
                .setLngLat(coordinates)
                .setHTML(`
                  <div class="p-2">
                    <h3 class="font-bold">${props?.id ?? 'N/A'}</h3>
                    <p>Tipo: ${props?.tipo ?? 'N/A'}</p>
                    <p>Presión: ${props?.pressure_mca?.toFixed(1) ?? 'N/A'} mca</p>
                    <p>Demanda: ${props?.demanda_base?.toFixed(2) ?? 'N/A'} l/s</p>
                  </div>
                `)
                .addTo(map);
            }
          }
        });

        // Cambiar cursor al hover
        map.on('mouseenter', 'nodos-layer', () => {
          map.getCanvas().style.cursor = 'pointer';
        });
        map.on('mouseleave', 'nodos-layer', () => {
          map.getCanvas().style.cursor = '';
        });
      } else {
        (map.getSource('nodos-source') as mapboxgl.GeoJSONSource).setData(nodos);
      }
    }
  };

  return (
    <div className="relative h-full w-full overflow-hidden">
      <MapContainer
        center={[-75.80, 8.89]}
        zoom={13}
        onMapLoad={handleMapLoad}
      />

      {/* KPIs flotantes */}
      <div className="absolute top-4 left-4 z-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 max-w-6xl">
        {kpisLoading ? (
          <>
            <KpiPanel title="IANC Global" value="..." icon={Droplet} />
            <KpiPanel title="Presión Promedio" value="..." icon={Activity} />
            <KpiPanel title="Alertas Activas" value="..." icon={AlertTriangle} />
            <KpiPanel title="Cloro Fuera de Rango" value="..." icon={TrendingUp} />
          </>
        ) : kpisError ? (
          <div className="col-span-full bg-red-500/20 backdrop-blur-md border border-red-500/50 rounded-xl p-4">
            <p className="text-red-200">Error cargando KPIs</p>
          </div>
        ) : kpis ? (
          <>
            <KpiPanel
              title="IANC Global"
              value={kpis.ianc_global_pct.toFixed(1)}
              unit="%"
              icon={Droplet}
            />
            <KpiPanel
              title="Presión Promedio"
              value={kpis.presion_promedio_mca.toFixed(1)}
              unit="mca"
              icon={Activity}
            />
            <KpiPanel
              title="Alertas Activas"
              value={kpis.alertas_activas}
              icon={AlertTriangle}
            />
            <KpiPanel
              title="Cloro Fuera de Rango"
              value={kpis.cloro_fuera_rango}
              unit="nodos"
              icon={TrendingUp}
            />
          </>
        ) : null}
      </div>

      {/* Panel inferior derecho */}
      <div className="absolute bottom-4 right-4 z-10">
        <div className="bg-background/80 backdrop-blur-md border-white/10 rounded-xl p-4 shadow-2xl">
          <p className="text-sm text-muted-foreground mb-2">Última simulación</p>
          <p className="text-lg font-bold text-foreground">
            {kpis?.ultima_simulacion
              ? new Date(kpis.ultima_simulacion).toLocaleTimeString('es-CO')
              : 'Cargando...'}
          </p>
        </div>
      </div>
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

3. **Validación visual:**
   - Abrir http://localhost:5173/dashboard
   - ✅ Mapa carga en <2s (estilo oscuro `dark-v11`)
   - ✅ Zoom fluido 60fps (usar scroll del mouse)
   - ✅ Tuberías visibles como líneas azules
   - ✅ Nodos visibles con colores por presión (rojo/amarillo/verde/azul)
   - ✅ Clic en nodo muestra popup con ID, tipo, presión, demanda
   - ✅ Cursor cambia a pointer al hover sobre nodos
   - ✅ 4 KPIs flotantes visibles con efecto blur (glassmorphism)
   - ✅ Responsive: probar en 1920x1080 y 1366x768

4. **Consola del navegador:**
   - Abrir DevTools → Console
   - ✅ Debe mostrar: "Mapa cargado: Map {...}"
   - ⚠️ Si muestra error de token: verificar `.env` y reiniciar `npm run dev`

**Commit:**
```bash
git add -A
git commit -m "feat(fase8.5b): mapbox hub with glassmorphism kpis and GeoJSON layers"
```

---

## 🎯 Entregables Completados

- ✅ Mapbox GL JS v3 instalado
- ✅ Token configurado en `.env` (no hardcodeado)
- ✅ `.env` añadido a `.gitignore`
- ✅ `MapContainer.tsx` con estilo `dark-v11`, centro Cereté, zoom 13
- ✅ `KpiPanel.tsx` reutilizable con glassmorphism
- ✅ Hook `useNodos()` y `useTuberias()` para cargar GeoJSON
- ✅ `DashboardView.tsx` con mapa a pantalla completa + 4 KPIs flotantes
- ✅ Data-driven styles: nodos coloreados por presión (interpolate)
- ✅ Popup interactivo al hacer clic en nodos
- ✅ Utilidad `cn()` para merge de clases Tailwind
- ✅ Mapa carga en <2s, zoom 60fps
- ✅ Responsive en 1920x1080 y 1366x768
- ✅ `tsc --noEmit` → 0 errores

**Siguiente paso:** Ejecutar `/run-8.5c` para implementar Data Layer + SimulationEngine + Spokes.