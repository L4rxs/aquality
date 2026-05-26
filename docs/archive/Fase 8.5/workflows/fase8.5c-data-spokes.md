# Sub-Workflow 8.5c — Data Layer + SimulationEngine + 4 Spokes Completos

**Trigger:** `/run-8.5c`
**Rol:** Frontend Architect (ver `.agents/personas/frontend-architect.md`)
**Dependencias:** Sub-workflows 8.5a y 8.5b completados.

---

## 🎯 Objetivo

Implementar la capa de datos con TanStack Query, autenticación con cookies HttpOnly, tipado hidráulico estricto, SimulationEngine con fallback al backend (Celery + WNTR), y las 4 vistas Spoke funcionales (Escenarios, Inteligencia, Calibración, Operaciones) conectadas a la API v8.0.

> 🎨 **NOTA:** Este workflow usa clases de Tailwind v4 (OKLCH). Las clases como `bg-green-500/20 text-green-300` funcionan igual que en v3, pero los colores base son OKLCH.

---

## 📋 Tareas Secuenciales

### **TAREA 1 — Crear Tipado Hidráulico Estricto**

**Crear `src/lib/types/hydraulic.ts`:**

```typescript
// ============================================================
// NODOS — Tipado alineado con secciones EPANET .inp
// ============================================================

export interface HydraulicNode {
  id: string;
  tipo: 'JUNCTION' | 'RESERVOIR' | 'TANK';
  posicion_x: number;
  posicion_y: number;
  elevacion_m?: number;
  demanda_base_lps?: number;
  patron_demanda?: string;
  // Resultados de simulación
  pressure_mca?: number;
  demanda_lps?: number;
  calidad_cloro_mgl?: number;
}

export interface HydraulicTank extends HydraulicNode {
  tipo: 'TANK';
  nivel_minimo_m: number;
  nivel_maximo_m: number;
  diametro_m?: number;
  nivel_inicial_m?: number;
}

export interface HydraulicReservoir extends HydraulicNode {
  tipo: 'RESERVOIR';
  nivel_base_m?: number;
}

export interface HydraulicJunction extends HydraulicNode {
  tipo: 'JUNCTION';
  coeficiente_emisor?: number;
}

// ============================================================
// TUBERÍAS — Tipado alineado con secciones EPANET .inp
// ============================================================

export interface HydraulicPipe {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  longitud_m: number;
  diametro_mm: number;
  rugosidad_mm?: number;
  estado: 'OPEN' | 'CLOSED' | 'CV';
  // Resultados de simulación
  flujo_m3h?: number;
  velocidad_ms?: number;
  perdida_carga_mkm?: number;
}

export interface HydraulicValve {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  tipo: 'PRV' | 'PSV' | 'FCV' | 'TCV' | 'GPV';
  diametro_mm: number;
  configuracion: {
    presion_ajustada_m?: number;  // PRV, PSV
    flujo_max_m3h?: number;       // FCV
    perdida_presion_fija_m?: number; // TCV
  };
}

export interface HydraulicPump {
  id: string;
  nodo_inicio: string;
  nodo_fin: string;
  curva_potencia?: string;
  potencia_kw?: number;
  estado: 'OPEN' | 'CLOSED';
}

// ============================================================
// SIMULACIÓN — Interfaces para resultados y configuración
// ============================================================

export interface SimulationConfig {
  duracion_hs: number;
  paso_hidraulico_s: number;
  paso_calidad_s: number;
  patron_tiempo?: string;
}

export interface SimulationResult {
  id: string;
  estado: 'running' | 'completed' | 'error' | 'pending';
  nodo_resultados: Record<string, HydraulicNode>;
  tuberia_resultados: Record<string, HydraulicPipe>;
  error?: string;
  creado_en: string;
  completado_en?: string;
}

// ============================================================
// KPIs — Resumen de métricas operacionales
// ============================================================

export interface KpiResumen {
  ianc_global_pct: number;
  presion_promedio_mca: number;
  alertas_activas: number;
  cloro_fuera_rango: number;
  nodos_presion_baja: number;
  nodos_presion_alta: number;
  demanda_total_lps: number;
  ultimo_indice_actualizacion: string;
  ultima_simulacion?: string;
}

// ============================================================
// ESCENARIOS — Editor what-if
// ============================================================

export interface Escenario {
  id: number;
  nombre: string;
  descripcion?: string;
  estado: 'borrador' | 'simulando' | 'completado' | 'error';
  configuracion: {
    nodo_id?: string;
    elemento_tipo?: 'valve' | 'pump' | 'pipe';
    accion: 'cerrar' | 'abrir' | 'ajustar';
    valor?: number;
  }[];
  resultados?: SimulationResult;
  creado_en: string;
  modificado_en: string;
}

// ============================================================
// INTELIGENCIA — Predicción y detección de anomalías
// ============================================================

export interface PrediccionDemanda {
  nodo_id: string;
  fecha_hora: string;
  demanda_predicha_lps: number;
  intervalo_confianza_low: number;
  intervalo_confianza_high: number;
  modelo: string;
}

export interface AnomaliaDetectada {
  id: number;
  nodo_id: string;
  tipo: 'fuga' | 'sensor_falla' | 'consumo_anomalo' | 'calidad';
  severidad: 'alta' | 'media' | 'baja';
  score: number;
  descripcion: string;
  detectada_en: string;
  confirmada: boolean;
}

// ============================================================
// CALIBRACIÓN — Historial y resultados
// ============================================================

export interface Calibracion {
  id: number;
  periodo_mes: number;
  periodo_anio: number;
  nodos_ajustados: number;
  mae_antes: number;
  mae_despues: number;
  estado: 'exitosa' | 'sospechosa' | 'fallida';
  parametros_cmq?: Record<string, number>;
  ejecutada_en: string;
}

// ============================================================
// ALERTAS — Sistema de notificaciones
// ============================================================

export interface Alerta {
  id: number;
  tipo: string;
  nodo_id?: string;
  severidad: 'critica' | 'alta' | 'media' | 'baja';
  descripcion: string;
  parametros?: Record<string, string | number>;
  creada_en: string;
  confirmada: boolean;
  resuelta_en?: string;
}
```

---

### **TAREA 2 — Configurar Axios Client con HttpOnly**

**Crear `src/lib/api/client.ts`:**

```typescript
import axios from 'axios';

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000',
  withCredentials: true, // Crucial: envía cookies HttpOnly automáticamente
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Interceptor para logging en desarrollo
if (import.meta.env.DEV) {
  apiClient.interceptors.request.use((config) => {
    console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`);
    return config;
  });

  apiClient.interceptors.response.use(
    (response) => {
      console.log(`[API] ✓ ${response.status} ${response.config.url}`);
      return response;
    },
    (error) => {
      console.error(`[API] ✗ ${error.response?.status} ${error.config?.url}:`, error.message);
      return Promise.reject(error);
    }
  );
}

// Interceptor para manejo de errores 401 (no autorizado)
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      console.warn('[Auth] Sesión expirada, redirigiendo a login...');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export { apiClient };
```

---

### **TAREA 3 — Crear SimulationEngine con Fallback**

**Crear `src/core/engine/SimulationEngine.ts`:**

```typescript
import { apiClient } from '@/lib/api/client';
import type { SimulationConfig, SimulationResult } from '@/lib/types/hydraulic';

// ============================================================
// Interfaz para el motor de simulación
// ============================================================

export interface ISimulationEngine {
  run(config: SimulationConfig): Promise<SimulationResult>;
  getStatus(simulationId: string): Promise<SimulationResult>;
  cancel(simulationId: string): Promise<void>;
}

// ============================================================
// Implementación: Backend Engine (FastAPI + Celery + WNTR)
// ============================================================

export class BackendEngine implements ISimulationEngine {
  private readonly POLL_INTERVAL_MS = 2_000;
  private readonly MAX_POLL_ATTEMPTS = 30;

  async run(config: SimulationConfig): Promise<SimulationResult> {
    // POST a FastAPI para iniciar tarea Celery
    const response = await apiClient.post<{ task_id: string }>(
      '/simulaciones/iniciar',
      config
    );

    const taskId = response.data.task_id;
    console.log(`[Simulation] Task iniciada: ${taskId}`);

    // Polling hasta completado o timeout
    return this.pollForCompletion(taskId);
  }

  private async pollForCompletion(taskId: string): Promise<SimulationResult> {
    for (let attempt = 0; attempt < this.MAX_POLL_ATTEMPTS; attempt++) {
      await this.delay(this.POLL_INTERVAL_MS);
      const status = await this.getStatus(taskId);

      if (status.estado === 'completed') {
        console.log(`[Simulation] ✓ Completada en ${attempt * 2}s`);
        return status;
      }

      if (status.estado === 'error') {
        throw new Error(`Simulación fallida: ${status.error}`);
      }

      console.log(`[Simulation] Polling... ${attempt + 1}/${this.MAX_POLL_ATTEMPTS}`);
    }

    throw new Error('Timeout: simulación no completó en tiempo esperado');
  }

  async getStatus(simulationId: string): Promise<SimulationResult> {
    const response = await apiClient.get<SimulationResult>(
      `/simulaciones/${simulationId}`
    );
    return response.data;
  }

  async cancel(simulationId: string): Promise<void> {
    await apiClient.post(`/simulaciones/${simulationId}/cancelar`);
  }

  private delay(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
}

// ============================================================
// Implementación stub: WASM Engine (Fase 8.5.2)
// ============================================================

export class WasmEngine implements ISimulationEngine {
  private wasmModule: unknown | null = null;

  async initialize(): Promise<void> {
    // TODO: Cargar módulo epanet-js WASM
    console.log('[WASM] Módulo no disponible — usar BackendEngine');
  }

  async run(config: SimulationConfig): Promise<SimulationResult> {
    throw new Error('WASM no implementado — usar BackendEngine');
  }

  async getStatus(simulationId: string): Promise<SimulationResult> {
    throw new Error('WASM no implementado — usar BackendEngine');
  }

  async cancel(simulationId: string): Promise<void> {
    console.log('[WASM] Cancelar no soportado en stub');
  }
}

// ============================================================
// Factory: detectar y usar el motor apropiado
// ============================================================

export function createSimulationEngine(): ISimulationEngine {
  // Por ahora, siempre usar BackendEngine
  // En Fase 8.5.2, detectar soporte WASM y usar WasmEngine con fallback
  return new BackendEngine();
}
```

---

### **TAREA 4 — Crear Hooks de Datos**

**Crear `src/lib/api/hooks/useKpis.ts`:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { KpiResumen } from '@/lib/types/hydraulic';

export function useKpis() {
  return useQuery<KpiResumen>({
    queryKey: ['kpis', 'resumen'],
    queryFn: async () => {
      const response = await apiClient.get<KpiResumen>('/kpis/resumen');
      return response.data;
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
```

**Crear `src/lib/api/hooks/useInteligencia.ts`:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { PrediccionDemanda, AnomaliaDetectada } from '@/lib/types/hydraulic';

export function usePrediccionDemanda(nodoId: string) {
  return useQuery<PrediccionDemanda[]>({
    queryKey: ['ia', 'prediccion', nodoId],
    queryFn: async () => {
      const response = await apiClient.get<PrediccionDemanda[]>(
        `/kpis/prediccion_demanda?nodo_id=${nodoId}`
      );
      return response.data;
    },
    enabled: !!nodoId,
    staleTime: 300_000,
  });
}

export function useAnomalias() {
  return useQuery<AnomaliaDetectada[]>({
    queryKey: ['ia', 'anomalias'],
    queryFn: async () => {
      const response = await apiClient.get<AnomaliaDetectada[]>('/alertas?tipo=anomalia_ia');
      return response.data;
    },
    staleTime: 60_000,
    refetchInterval: 300_000,
  });
}
```

**Crear `src/lib/api/hooks/useCalibraciones.ts`:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Calibracion } from '@/lib/types/hydraulic';

export function useCalibraciones() {
  return useQuery<Calibracion[]>({
    queryKey: ['calibraciones', 'historial'],
    queryFn: async () => {
      const response = await apiClient.get<Calibracion[]>('/calibracion/historial');
      return response.data;
    },
    staleTime: 300_000,
  });
}
```

**Crear `src/lib/api/hooks/useAlertas.ts`:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Alerta } from '@/lib/types/hydraulic';

export function useAlertas(severidad?: string) {
  return useQuery<Alerta[]>({
    queryKey: ['alertas', severidad ?? 'todas'],
    queryFn: async () => {
      const params = severidad ? `?severidad=${severidad}` : '';
      const response = await apiClient.get<Alerta[]>(`/alertas${params}`);
      return response.data;
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
```

**Crear `src/lib/api/hooks/useEscenarios.ts`:**
```typescript
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Escenario } from '@/lib/types/hydraulic';

export function useEscenarios() {
  return useQuery<Escenario[]>({
    queryKey: ['escenarios'],
    queryFn: async () => {
      const response = await apiClient.get<Escenario[]>('/escenarios');
      return response.data;
    },
  });
}
```

---

### **TAREA 5 — Actualizar Vistas Spoke con Datos Reales**

**Actualizar `src/features/escenarios/EscenariosView.tsx`:**
```typescript
import { useEscenarios } from '@/lib/api/hooks/useEscenarios';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FlaskConical } from 'lucide-react';

export function EscenariosView() {
  const { data: escenarios, isLoading, error } = useEscenarios();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <FlaskConical className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Escenarios What-If</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Historial de Escenarios</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando escenarios...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando escenarios</p>
          ) : escenarios && escenarios.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Nombre</TableHead>
                  <TableHead>Estado</TableHead>
                  <TableHead>Creado</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {escenarios.map((esc) => (
                  <TableRow key={esc.id}>
                    <TableCell>{esc.id}</TableCell>
                    <TableCell>{esc.nombre}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        esc.estado === 'completado' ? 'bg-green-500/20 text-green-300' :
                        esc.estado === 'simulando' ? 'bg-blue-500/20 text-blue-300' :
                        esc.estado === 'error' ? 'bg-red-500/20 text-red-300' :
                        'bg-gray-500/20 text-gray-300'
                      }`}>
                        {esc.estado}
                      </span>
                    </TableCell>
                    <TableCell>{new Date(esc.creado_en).toLocaleDateString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">No hay escenarios creados</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
```

**Actualizar `src/features/inteligencia/InteligenciaView.tsx`:**
```typescript
import { useAnomalias } from '@/lib/api/hooks/useInteligencia';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Brain, AlertTriangle } from 'lucide-react';

export function InteligenciaView() {
  const { data: anomalias, isLoading, error } = useAnomalias();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <Brain className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Inteligencia Predictiva</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5" />
            Anomalías Detectadas (STUMPY + Isolation Forest)
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando anomalías...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando anomalías</p>
          ) : anomalias && anomalias.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Nodo</TableHead>
                  <TableHead>Tipo</TableHead>
                  <TableHead>Severidad</TableHead>
                  <TableHead>Score</TableHead>
                  <TableHead>Detectada</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {anomalias.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="font-mono">{a.nodo_id}</TableCell>
                    <TableCell>{a.tipo}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        a.severidad === 'alta' ? 'bg-red-500/20 text-red-300' :
                        a.severidad === 'media' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-blue-500/20 text-blue-300'
                      }`}>
                        {a.severidad}
                      </span>
                    </TableCell>
                    <TableCell>{a.score.toFixed(3)}</TableCell>
                    <TableCell>{new Date(a.detectada_en).toLocaleString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin anomalías detectadas ✓</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Predicción de Demanda 24h (N-HiTS)</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground">
            Gráfico de series de tiempo con Recharts — implementar en Fase 8.5.x
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
```

**Actualizar `src/features/calibracion/CalibracionView.tsx`:**
```typescript
import { useCalibraciones } from '@/lib/api/hooks/useCalibraciones';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Settings, TrendingDown } from 'lucide-react';

export function CalibracionView() {
  const { data: calibraciones, isLoading, error } = useCalibraciones();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <Settings className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Calibración Hidráulica</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <TrendingDown className="h-5 w-5" />
            Historial de Calibraciones (MAE antes/después)
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando historial...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando calibraciones</p>
          ) : calibraciones && calibraciones.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Fecha</TableHead>
                  <TableHead>Período</TableHead>
                  <TableHead>Nodos</TableHead>
                  <TableHead>MAE Antes</TableHead>
                  <TableHead>MAE Después</TableHead>
                  <TableHead>Estado</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {calibraciones.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell>{new Date(c.ejecutada_en).toLocaleDateString('es-CO')}</TableCell>
                    <TableCell>{c.periodo_mes}/{c.periodo_anio}</TableCell>
                    <TableCell>{c.nodos_ajustados}</TableCell>
                    <TableCell>{Number(c.mae_antes).toFixed(2)} mca</TableCell>
                    <TableCell className={Number(c.mae_despues) < Number(c.mae_antes) ? 'text-green-500' : 'text-red-500'}>
                      {Number(c.mae_despues).toFixed(2)} mca
                    </TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        c.estado === 'exitosa' ? 'bg-green-500/20 text-green-300' :
                        c.estado === 'sospechosa' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-red-500/20 text-red-300'
                      }`}>
                        {c.estado}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin calibraciones ejecutadas aún</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
```

**Actualizar `src/features/operaciones/OperacionesView.tsx`:**
```typescript
import { useAlertas } from '@/lib/api/hooks/useAlertas';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { AlertCircle, MapPin } from 'lucide-react';

export function OperacionesView() {
  const { data: alertas, isLoading, error } = useAlertas();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <AlertCircle className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Operaciones y Alertas</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MapPin className="h-5 w-5" />
            Alertas Activas del Sistema
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando alertas...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando alertas</p>
          ) : alertas && alertas.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tipo</TableHead>
                  <TableHead>Nodo</TableHead>
                  <TableHead>Severidad</TableHead>
                  <TableHead>Descripción</TableHead>
                  <TableHead>Creada</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {alertas.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="font-mono text-xs">{a.tipo}</TableCell>
                    <TableCell>{a.nodo_id ?? '—'}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        a.severidad === 'critica' ? 'bg-red-600/30 text-red-200' :
                        a.severidad === 'alta' ? 'bg-red-500/20 text-red-300' :
                        a.severidad === 'media' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-blue-500/20 text-blue-300'
                      }`}>
                        {a.severidad}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-md truncate">{a.descripcion}</TableCell>
                    <TableCell>{new Date(a.creada_en).toLocaleString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin alertas activas ✓</p>
          )}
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

2. **Build de producción:**
   ```bash
   npm run build
   # Debe completar sin errores ni warnings
   ```

3. **Dev server:**
   ```bash
   npm run dev
   # Debe levantar en http://localhost:5173
   ```

4. **Login con cookie HttpOnly:**
   - Abrir http://localhost:5173
   - Login con credenciales admin (backend v8.0)
   - Verificar en DevTools → Application → Cookies que existe cookie `access_token` con flag `HttpOnly`
   - Navegar a /dashboard → KPIs cargan desde API
   - Verificar en Network tab que las requests incluyen la cookie automáticamente

5. **Vistas Spoke funcionales:**
   - `/escenarios` → Tabla con escenarios existentes
   - `/inteligencia` → Tabla de anomalías detectadas
   - `/calibracion` → Historial MAE antes/después
   - `/operaciones` → Alertas activas

6. **Zero regresiones backend:**
   ```bash
   docker exec bm_app pytest tests/ -v --tb=short
   # Debe mostrar: 105 passed ✅
   ```

**Commit:**
```bash
git add -A
git commit -m "feat(fase8.5c): data layer with tanstack query, httponly auth, simulation engine, spokes"
```

---

## 🎯 Entregables Completados

- ✅ `QueryClientProvider` configurado con `staleTime: 60_000`, `retry: 2`
- ✅ Axios con `withCredentials: true` (cookies HttpOnly automáticas)
- ✅ Interceptors de logging (dev) y manejo de errores
- ✅ Tipado hidráulico estricto alineado con secciones EPANET `.inp`
- ✅ `ISimulationEngine` con `BackendEngine` funcional (polling 2s × 30 intentos)
- ✅ `WasmEngine` stub para Fase 8.5.2
- ✅ 6 hooks de TanStack Query: `useKpis`, `useEscenarios`, `useInteligencia`, `useCalibraciones`, `useAlertas`, `useRedHidraulica`
- ✅ Dashboard actualizado con datos reales de API
- ✅ 4 vistas Spoke funcionales con tablas, semáforos de color y manejo de estados
- ✅ `tsc --noEmit` → 0 errores
- ✅ `npm run build` exitoso
- ✅ Login con cookie HttpOnly funciona contra backend v8.0
- ✅ Zero regresiones en 105 tests backend

**Siguiente paso:** Generar `docs/08.5-fase8.5-resumen.md` con hitos alcanzados.