# Workflow Maestro — Fase 8.5: BlueMetrics Web Platform

**Trigger:** `/run-fase8.5-master`
**Rol:** Orquestador Principal
**Objetivo:** Coordinar la construcción completa del nuevo frontend React 18 + Vite + TypeScript Strict, reemplazando la Fase 8 obsoleta sin tocar el backend v8.0 (105 tests passing, 7 contenedores Docker activos).

---

## 🎯 Contexto Crítico

> ⚠️ **ADVERTENCIA:** La Fase 8 original (React + MapLibre + Martin MVT + deck.gl) fue declarada **obsoleta** por:
> - Diseño UX/UI deficiente (no cumple estándares SaaS premium)
> - Arquitectura monolítica frontend (estado acoplado Context + React Query)
> - Simulación server-side only (latencia alta en what-if)
> - Sin tipado estricto (interfaces genéricas)
> - Martin MVT + deck.gl overkill para ≤5 usuarios y redes 1k-8k nodos
>
> La **Fase 8.5 reemplaza completamente** la Fase 8, manteniendo el backend v8.0 intacto (105 tests passing, 7 contenedores Docker, zero regresiones).

> ℹ️ **NOTA:** El backend está en versión **v8.0** (no v7.5). Ver `ESTADO_ACTUAL_PROYECTO.md` y `README.md` para detalles de endpoints y tablas.

> 🎨 **STACK MODERNO 2026:** Tailwind CSS v4 con colores OKLCH y shadcn/ui optimizado nativamente. Sin `tailwind.config.js` ni `postcss.config.js`. Todo se configura en CSS nativo con `@theme`.

---

## 📋 STEPs Secuenciales (Obligatorios)

### **STEP 0 — Limpieza Controlada [OBLIGATORIO]**

**Acciones:**
1. Backup de artefactos Fase 8:
   ```powershell
   New-Item -ItemType Directory -Force -Path backups
   Compress-Archive -Path frontend/gerencia -DestinationPath backups/backup-fase8-2026-05-22.zip
   ```

2. Eliminar directorios obsoletos:
   ```bash
   rm -rf frontend/gerencia pwa/build
   ```

3. Comentar servicios frontend en `docker-compose.yml`:
   ```yaml
   # bm-mapa-gerencia:  # COMENTADO — Fase 8 obsoleta
   # bm-martin:         # COMENTADO — MVT overkill
   # bm-pwa:            # COMENTADO — PWA cuadrillas (Fase 5 legacy)
   ```

4. Commit de limpieza:
   ```bash
   git add -A && git commit -m "chore(fase8): remove obsolete frontend before v8.5"
   ```

**Gate de Validación:**
- ✅ `docker compose ps` muestra 7 servicios (sin frontend legacy)
- ✅ `frontend/` vacío o solo contiene estructura nueva
- ✅ Commit registrado en git history

---

### **STEP 1 — Análisis del Entorno**

**Acciones:**
1. Verificar Node.js y npm:
   ```bash
   node --version  # Debe ser v20.0.0+
   npm --version   # Debe ser 10.0.0+
   ```

2. Verificar backend v8.0 corriendo:
   ```bash
   curl -s http://localhost:8000/health | jq
   # Debe retornar: {"status": "healthy", "version": "8.0.0", ...}
   ```

3. Verificar tests passing:
   ```bash
   docker exec bm_app pytest tests/ -v --tb=short
   # Debe mostrar: 105 passed ✅
   ```

**Gate de Validación:**
- ✅ Node 20+, npm 10+
- ✅ Backend responde en `localhost:8000`
- ✅ 105 tests passing (zero regresiones)

---

### **STEP 2 — Ejecutar Sub-Workflow `/run-8.5a`**

**Trigger:** `/run-8.5a`
**Archivo:** `.agents/workflows/fase8.5a-scaffold-layout.md`

**Entregables:**
- Scaffold Vite + React + TypeScript Strict
- **Tailwind v4 + shadcn/ui 2026 (OKLCH colors, `@tailwindcss/vite` plugin)**
- Estructura feature-based (`core/`, `features/`, `lib/`)
- Zustand stores (`uiStore.ts`)
- Router con `createBrowserRouter` (Hub + Spokes)
- Layout dinámico (sidebar colapsada en Hub, expandida en Spokes)

**Gate de Validación:**
- ✅ `npm run dev` levanta app vacía
- ✅ `tsc --noEmit` → 0 errores
- ✅ Navegación funcional entre `/dashboard` y `/escenarios`
- ✅ Sidebar colapsa/expande según ruta

---

### **STEP 3 — Ejecutar Sub-Workflow `/run-8.5b`**

**Trigger:** `/run-8.5b`
**Archivo:** `.agents/workflows/fase8.5b-mapbox-hub.md`

**Entregables:**
- Mapbox GL JS v3 integrado (estilo `dark-v11`)
- Token en `.env` (nunca hardcodeado)
- Hub `/dashboard` con mapa a pantalla completa
- Capas GeoJSON de nodos y tuberías con data-driven styles
- KPIs flotantes con efecto Glassmorphism (`bg-background/80 backdrop-blur-md`)
- Componentes shadcn/ui (`Card`, `CardHeader`, `CardTitle`, `CardContent`)
- Iconos lucide-react (`Droplet`, `Activity`, `AlertTriangle`, `TrendingUp`)

**Gate de Validación:**
- ✅ Mapa carga en <2s
- ✅ Zoom fluido 60fps
- ✅ Nodos visibles con colores por presión (rojo/amarillo/verde/azul)
- ✅ Tuberías visibles como líneas azules
- ✅ Paneles flotantes visibles con blur
- ✅ Responsive en 1920x1080 y 1366x768

---

### **STEP 4 — Ejecutar Sub-Workflow `/run-8.5c`**

**Trigger:** `/run-8.5c`
**Archivo:** `.agents/workflows/fase8.5c-data-spokes.md`

**Entregables:**
- TanStack Query configurado (`staleTime: 60_000`, `retry: 2`)
- Axios con `withCredentials: true` (cookies HttpOnly)
- Tipado hidráulico estricto (`HydraulicNode`, `HydraulicPipe`, etc.)
- `ISimulationEngine` con fallback al backend (Celery + WNTR)
- Hooks para cada Spoke (`useKpis`, `useEscenarios`, `useInteligencia`, `useCalibraciones`, `useAlertas`, `useRedHidraulica`)
- Vistas Spoke funcionales (`/escenarios`, `/inteligencia`, `/calibracion`, `/operaciones`) conectadas a API v8.0

**Gate de Validación:**
- ✅ `tsc --noEmit` → 0 errores
- ✅ `npm run build` exitoso
- ✅ Login con cookie HttpOnly funciona contra backend v8.0
- ✅ Zero regresiones en `docker exec bm_app pytest tests/` (105 tests passing)

---

### **STEP 5 — Generación de Artefacto Final**

**Acción:** Crear `docs/08.5-fase8.5-resumen.md`

**Contenido:**
- Hitos alcanzados en Fase 8.5
- Stack tecnológico final (**Tailwind v4 + shadcn/ui 2026**)
- Estructura de carpetas
- Gates superados
- Próximos pasos (Fase 8.5.2 — WASM Engine)

**Commit final:**
```bash
git add -A && git commit -m "feat(fase8.5): complete web platform with Hub & Spoke architecture"
```

---

## 🔒 Reglas de Oro (No Negociables)

1. **No saltar STEPs sin validación:** Cada STEP tiene gates obligatorios. Si un gate falla, NO continuar.
2. **Zero regresiones en backend v8.0:** Cero modificaciones a FastAPI, Celery, esquema BD o tests (105 tests passing).
3. **TypeScript strict obligatorio:** `tsc --noEmit` debe pasar en cada STEP. Cero `any` excepto en boundaries de Web Worker (Fase 8.5.2).
4. **Seguridad HttpOnly:** JWT SOLO en cookies. Cero `localStorage.setItem('token', ...)`. Axios con `withCredentials: true`.
5. **Mapbox token en `.env`:** Nunca hardcodear `pk.eyJ1IjoiYmx1ZW1ldH...` en código.
6. **Artefacto sin colisión:** Generar `08.5-fase8.5-resumen.md` (NO `08-fase8-resumen.md` que ya existe).
7. **Consultar `.agents/rules/fase8.5-standards.md`:** Reglas de ingeniería obligatorias en cada commit.
8. **Actuar como persona de `.agents/personas/frontend-architect.md`:** Contexto y límites del rol.

---

## 📊 Resumen de Entregables

| STEP | Entregable | Gate |
|------|-----------|------|
| 0 | Limpieza de Fase 8 obsoleta | `docker compose ps` muestra 7 servicios |
| 1 | Entorno validado | Node 20+, backend healthy, 105 tests passing |
| 2 | Scaffold + Routing + Layout + Tailwind v4 | `npm run dev`, `tsc --noEmit` 0 errores |
| 3 | Mapbox Hub + KPIs Glassmorphism + GeoJSON layers | Mapa <2s, 60fps, capas visibles, responsive |
| 4 | Data Layer + SimulationEngine + Spokes completos | Build exitoso, login HttpOnly, zero regresiones |
| 5 | Artefacto `08.5-fase8.5-resumen.md` | Commit final registrado |

---

## 🚀 Ejecución

Para iniciar este workflow, ejecuta en tu IDE:

```
/run-fase8.5-master
```

El orquestador ejecutará automáticamente los 5 STEPs secuenciales, validando cada gate antes de continuar.