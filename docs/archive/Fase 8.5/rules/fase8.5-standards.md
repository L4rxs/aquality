# Reglas de Ingeniería — Fase 8.5 (BlueMetrics Web Platform)

**Alcance:** Cualquier commit en la rama `feature/fase-8.5-web-platform` o subsecuentes relacionadas con el frontend.
**Autoridad:** Frontend Architect (ver `.agents/personas/frontend-architect.md`)

---

## 1. TypeScript (Obligatorio)

```json
// tsconfig.json — NO RELAJAR
{
  "compilerOptions": {
    "strict": true,
    "noImplicitAny": true,
    "strictNullChecks": true,
    "strictFunctionTypes": true,
    "strictBindCallApply": true,
    "strictPropertyInitialization": true,
    "noImplicitThis": true,
    "alwaysStrict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noImplicitReturns": true,
    "noFallthroughCasesInSwitch": true,
    "exactOptionalPropertyTypes": true,
    "noUncheckedIndexedAccess": true
  }
}
```

### Reglas específicas:
- ❌ **Prohibido:** `any`, `@ts-ignore`, `@ts-nocheck`, `as unknown as X`
- ✅ **Permitido:** `unknown` (con type guards), `Record<string, unknown>` (para JSON genérico)
- ✅ **Interfaces alineadas 1:1 con secciones EPANET `.inp`:** `HydraulicNode`, `HydraulicPipe`, `HydraulicValve`, `HydraulicPump`
- ✅ **Todos los tipos exportados deben estar en `src/lib/types/`**
- ✅ **`tsc --noEmit` debe pasar antes de cada commit** (Husky pre-commit hook obligatorio)

---

## 2. UI / Componentes

### Stack permitido:
- ✅ `shadcn/ui` (componentes en `src/components/ui/`) — **optimizado para Tailwind v4**
- ✅ `lucide-react` (iconos)
- ✅ `recharts` (gráficos)
- ✅ `class-variance-authority`, `clsx`, `tailwind-merge` (utilidades de clase)
- ✅ **`tailwindcss` v4 con `@tailwindcss/vite` plugin** (colores OKLCH en `@theme`)

### Stack prohibido:
- ❌ Material-UI, Ant Design, Chakra UI, Bootstrap
- ❌ Styled Components, Emotion (usar Tailwind)
- ❌ CSS Modules (preferir utility-first)
- ❌ Importar CSS puro (excepto `mapbox-gl/dist/mapbox-gl.css`)
- ❌ **`tailwind.config.js`** (Tailwind v4 no lo usa — todo va en `src/index.css` con `@theme`)
- ❌ **`postcss.config.js`** (Tailwind v4 usa plugin de Vite directamente)

### Convenciones:
- Componentes como **function declarations** (no arrow): `export function KpiPanel() {}`
- Props como **interface**, no `type`: `interface KpiPanelProps { ... }`
- Un componente por archivo, nombre del archivo = nombre del componente
- Componentes de features en `src/features/<feature>/<Component>.tsx`
- Componentes reutilizables en `src/components/`

### Tailwind v4 specifics:
- ✅ Usar `@import "tailwindcss"` en lugar de `@tailwind base/components/utilities`
- ✅ Definir colores en `@theme { --color-primary: oklch(...) }`
- ✅ Las clases utility (`bg-primary`, `text-foreground`) funcionan igual que en v3
- ✅ shadcn/ui genera componentes con `data-slot` para mejor integración

---

## 3. Gestión de Estado

### Separación estricta:
| Tipo de estado | Herramienta | Ubicación |
|----------------|-------------|-----------|
| UI (sidebar, tema, modales) | **Zustand** | `src/core/state/uiStore.ts` |
| Simulación (resultados, delta) | **Zustand** | `src/core/state/simStore.ts` |
| Servidor (API data, cache) | **TanStack Query** | Hooks en `src/lib/api/hooks/` |
| Formularios | **React Hook Form** | Local al componente |

### Prohibido:
- ❌ `React.Context` para datos de API (usar TanStack Query)
- ❌ `React.Context` para estado global complejo (usar Zustand)
- ❌ Prop-drilling más de 2 niveles
- ❌ Mutar estado directamente (`state.value = x`)

---

## 4. Seguridad

### JWT y autenticación:
- ✅ JWT **SOLO** en cookies `HttpOnly` + `Secure` + `SameSite=Lax`
- ✅ Axios con `withCredentials: true` (automáticamente envía cookies)
- ❌ **PROHIBIDO:** `localStorage.setItem('token', ...)`
- ❌ **PROHIBIDO:** `sessionStorage` para tokens
- ❌ **PROHIBIDO:** Header `Authorization: Bearer ...` manual

### Variables de entorno:
- ✅ Mapbox token en `VITE_MAPBOX_TOKEN` (nunca hardcodeado)
- ✅ API URL en `VITE_API_URL`
- ✅ `.env` en `.gitignore` (obligatorio)
- ❌ **PROHIBIDO:** Secrets, API keys o credenciales en código fuente

### Validación de datos:
- ✅ Validar responses con tipos TS estrictos
- ✅ Sanitizar inputs de usuario antes de renderizar (prevenir XSS)
- ✅ Nunca usar `dangerouslySetInnerHTML` sin sanitización

---

## 5. Mapbox GL JS

### Configuración:
- ✅ Estilo oficial: `mapbox://styles/mapbox/dark-v11`
- ✅ Token en `.env`, cargado vía `import.meta.env.VITE_MAPBOX_TOKEN`
- ✅ Controles: `NavigationControl` (top-right), `ScaleControl` (bottom-left)
- ✅ `attributionControl: false` (atribución en footer propio)

### Performance:
- ✅ Usar `map.getSource(id).setData(geojson)` para updates (nunca `removeLayer` + `addLayer`)
- ✅ Debounce de 200ms en filtros de tiempo/zoom
- ✅ Lazy load del mapa en rutas que no lo necesitan
- ❌ **PROHIBIDO:** Recrear instancia `mapboxgl.Map` en re-renders

### Capas:
- ✅ Nodos: `circle` layer con `circle-color` data-driven por `pressure_mca`
- ✅ Tuberías: `line` layer con `line-color` data-driven
- ✅ Usar `filter` para mostrar/ocultar por tipo
- ✅ Popups con `mapboxgl.Popup` (no componentes React dentro del mapa)

---

## 6. Performance

### Reglas generales:
- ✅ Lazy load de rutas Spoke con `React.lazy` + `Suspense`
- ✅ Memoizar componentes pesados con `React.memo`
- ✅ Memoizar callbacks con `useCallback` (solo si es necesario)
- ✅ Memoizar cálculos con `useMemo` (solo si es costoso)
- ✅ Virtualizar listas >100 items (usar `@tanstack/react-virtual`)

### Simulación:
- ✅ `epanet-js` **SIEMPRE** en Web Worker (Fase 8.5.2)
- ✅ Nunca ejecutar simulaciones en main thread
- ✅ Destruir instancia WASM al cambiar de municipio o cerrar sesión

### Validación:
- ✅ Lighthouse Performance > 90 en desktop
- ✅ Bundle size < 200KB gzip (excluyendo mapbox-gl)
- ✅ First Contentful Paint < 1.5s

---

## 7. Backend (Zero Regressions)

### Reglas absolutas:
- ❌ **PROHIBIDO:** Modificar FastAPI, Celery, esquema BD o tests v8.0
- ❌ **PROHIBIDO:** Cambiar firma de endpoints existentes
- ✅ Solo consumir endpoints existentes + 3 nuevos:
  - `GET /api/v1/red/modelo_inp` (descarga .inp calibrado)
  - `GET /api/v1/red/modelo_version` (hash SHA256 del .inp activo)
  - `POST /api/v1/escenarios/persistir` (valida y guarda what-if)

### Validación:
- ✅ `docker exec bm_app pytest tests/` → 105 passed antes y después de cada cambio
- ✅ Zero cambios en `docker-compose.yml` (excepto añadir servicio frontend si es necesario)
- ✅ Respetar CORS y cookies HttpOnly configurados en backend

---

## 8. Testing y QA

### Pre-commit hooks (Husky):
```bash
npx tsc --noEmit              # TypeScript strict
npm run lint                  # ESLint
npm run format:check          # Prettier
```

### Testing manual obligatorio:
- ✅ Navegación funcional entre todas las rutas
- ✅ Responsive en 1920x1080 y 1366x768
- ✅ Login con cookie HttpOnly funciona
- ✅ KPIs cargan desde API
- ✅ Zero errores en consola del navegador

### Testing E2E (Playwright) — Heredado de Fase 8

La Fase 8 implementó tests E2E con Playwright (`gerencia-flow.spec.ts`). La Fase 8.5 debe mantener y extender esta cobertura.

**Ubicación:** `frontend/bluemetrics-web/e2e/`

**Tests obligatorios:**
1. **Login flow:** Usuario ingresa credenciales → cookie HttpOnly se establece → redirige a /dashboard
2. **Dashboard load:** Mapa carga en <3s, KPIs visibles, nodos renderizados
3. **Navegación Hub & Spoke:** Clic en sidebar → cambia ruta → sidebar colapsa/expande correctamente
4. **Escenarios what-if:** Crear escenario → POST a backend → polling hasta completado → resultados visibles

**Comandos:**
```bash
# Instalar Playwright
npm install -D @playwright/test
npx playwright install chromium

# Ejecutar tests E2E
npm run test:e2e

# Modo UI (debugging)
npm run test:e2e -- --ui
```

**Configuración `playwright.config.ts`:**
```typescript
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: 'html',
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: {
    command: 'npm run dev',
    url: 'http://localhost:5173',
    reuseExistingServer: !process.env.CI,
  },
});
```

**Gate de validación:**
- ✅ `npm run test:e2e` → todos los tests passing
- ✅ Cobertura mínima: login, dashboard, navegación, escenarios

---

## 9. Git y Versionado

### Branches:
- `main` — producción estable
- `develop` — integración
- `feature/fase-8.5-web-platform` — desarrollo de esta fase
- `feature/fase-8.5.x-<modulo>` — sub-features (ej: `fase-8.5b-mapbox-hub`)

### Commits (Conventional Commits):
```
feat(fase8.5): add mapbox hub with glassmorphism kpis
fix(map): resolve token loading race condition
refactor(engine): extract simulation engine interface
docs(agents): update fase8.5 workflows
chore(deps): upgrade mapbox-gl to v3.x
test(hooks): add useKpis unit tests
```

### Pull Requests:
- ✅ Revisión obligatoria por Frontend Architect
- ✅ Todos los checks de CI deben pasar (tsc, lint, build)
- ✅ Descripción clara de cambios y pruebas realizadas
- ✅ Screenshots o videos de cambios visuales

---

## 10. Documentación

### Obligatoria:
- ✅ README.md actualizado con stack y setup
- ✅ Comentarios JSDoc en funciones públicas complejas
- ✅ `.agents/` actualizado si cambian workflows o reglas
- ✅ `docs/08.5-fase8.5-resumen.md` con hitos al finalizar

### Prohibido:
- ❌ Comentarios obsoletos o código comentado sin razón
- ❌ TODOs sin issue tracker asociado
- ❌ Documentación duplicada (una sola fuente de verdad)

---

## 11. Accesibilidad (a11y)

### Reglas básicas:
- ✅ Todos los elementos interactivos con `aria-label` o texto visible
- ✅ Contraste de color mínimo 4.5:1 (validar con WebAIM Contrast Checker)
- ✅ Navegación completa con teclado (Tab, Enter, Escape)
- ✅ Focus visible en todos los elementos interactivos
- ✅ Iconos decorativos con `aria-hidden="true"`

### Componentes shadcn/ui:
- ✅ Ya cumplen WCAG 2.1 AA por defecto
- ✅ No modificar accesibilidad interna sin justificación

---

## 12. Monitoring y Logs

### Frontend:
- ✅ Logs estructurados en `console.log` (solo dev)
- ✅ Error boundaries en rutas críticas
- ✅ Captura de errores no manejados (enviar a backend si es crítico)

### Backend (no modificar):
- ✅ Respetar logs JSON estructurados de FastAPI
- ✅ No añadir endpoints de monitoring sin aprobación

---

## 📋 Checklist Pre-Commit

Antes de cada commit, verifica:

- [ ] `npx tsc --noEmit` → 0 errores
- [ ] `npm run lint` → 0 warnings
- [ ] `npm run build` → exitoso
- [ ] `npm run dev` → app levanta sin errores
- [ ] Navegación funcional entre rutas
- [ ] Login con cookie HttpOnly funciona
- [ ] Zero errores en consola del navegador
- [ ] `docker exec bm_app pytest tests/` → 105 passed
- [ ] Commit sigue Conventional Commits
- [ ] Documentación actualizada si aplica

---

## 🚨 Violaciones y Consecuencias

| Violación | Severidad | Acción |
|-----------|-----------|--------|
| Uso de `any` | Alta | Rechazo de PR, refactor obligatorio |
| JWT en `localStorage` | Crítica | Rollback inmediato, revisión de seguridad |
| Modificar backend v8.0 | Crítica | Rechazo de PR, zero regresiones obligatorio |
| `epanet-js` en main thread | Alta | Rechazo de PR, migrar a Web Worker |
| Hardcode de tokens | Alta | Rechazo de PR, mover a `.env` |
| Skip de `tsc --noEmit` | Media | Warning en CI, no merge hasta corregir |
| **Crear `tailwind.config.js`** | Media | Rechazo, migrar a `@theme` en CSS |

---

**Última actualización:** 2026-05-22
**Versión:** 1.2 (actualizada para Tailwind v4 + OKLCH + shadcn/ui 2026)
**Aprobado por:** Frontend Architect