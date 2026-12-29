# Aquality — Frontend Application

## 1. Descripción del Proyecto
**Aquality** es la cabina de control virtual y gemelo digital hidráulico para la red de agua potable del municipio de **Cereté, Córdoba, Colombia**. Diseñado bajo estándares SCADA profesionales y una arquitectura orientada a la resiliencia en tiempo real, permite la supervisión física, inferencia analítica (demanda horaria) y simulación asíncrona de maniobras operacionales de red.

---

## 2. Stack Tecnológico
La aplicación está construida sobre las siguientes tecnologías premium de frontend:
- **Framework Principal**: [Next.js 16.x (Turbopack)](https://nextjs.org) con App Router y Server Components.
- **Estilos**: [Tailwind CSS v4](https://tailwindcss.com) ofreciendo una estética oscura de vidriomorfismo y contrastes de neón SCADA.
- **GIS e Interactividad Geográfica**: [MapLibre GL JS 5.x](https://maplibre.org) con data-driven styling y teselas vectoriales MVT que sirve la API.
- **Gráficos de Telemetría**: [Apache ECharts 6.x](https://echarts.apache.org) utilizando el motor acelerado por GPU **Canvas Renderer** para navegación fluida a 60 FPS estables.
- **Gestor de Estado**: [Zustand 5.x](https://github.com/pmndrs/zustand) dividiendo estados geográficos de referencias de instancias reactivas.
- **Cálculo hidráulico**: siempre en el backend (WNTR con EPANET 2.2, tareas Celery). El navegador no simula ni funciona sin conexión: se retiró el motor WASM y no hay PWA (decisión de producto, `docs/proximos-pasos/PLAN_MAESTRO.md` §1.2; ver `docs/archive/`).
- **Cola de Datos**: [TanStack Query 5.x (React Query)](https://tanstack.com/query) para consumo asíncrono y polling adaptativo.
- **Framework de Testing**: [Playwright 1.x](https://playwright.dev) para validación de flujos de extremo a extremo.

---

## 3. Requisitos Previos
Antes de levantar el frontend, asegúrese de contar con:
- **Node.js**: Versión `20.x` o superior.
- **Docker** y **Docker Compose**: Para ejecutar la API central de Aquality, que también sirve las teselas del mapa.

---

## 4. Instalación y Puesta en Marcha

1. **Instalar dependencias de desarrollo y testing:**
   ```bash
   npm install
   npx playwright install chromium
   ```

2. **Iniciar el servidor de desarrollo en el puerto 3002:**
   ```bash
   npm run dev -- -p 3002
   ```

3. **Compilar el proyecto para producción:**
   ```bash
   npm run build
   ```

4. **Levantar el build de producción local:**
   ```bash
   npm run start -- -p 3002
   ```

---

## 5. Variables de Entorno
Cree un archivo `.env.local` en la raíz de este directorio para configurar los endpoints del backend:
```env
# URL de la API del Gemelo Digital (FastAPI de Aquality)
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1

# Dirección base de las teselas del mapa (las sirve la API; este es el valor por defecto)
NEXT_PUBLIC_MARTIN_URL=http://localhost:8000/api/v1/tiles
```

---

## 6. Scripts Disponibles
- `npm run dev`: Inicia el servidor de desarrollo de Next.js (Turbopack).
- `npm run build`: Compila la aplicación optimizándola para producción (TypeScript strict check + estática).
- `npm run start`: Inicia el servidor en producción local.
- `npm run lint`: Ejecuta el analizador de código estático ESLint.
- `npx playwright test`: Ejecuta los 5 flujos críticos de tests E2E locales de Playwright.

---

## 7. Estructura de Carpetas (Arquitectura Modular)
La estructura sigue un diseño basado en características y responsabilidades aisladas (Features):
```text
frontend/aquality-web/
├── e2e/                             # Especificaciones de pruebas E2E de Playwright
│   └── aquality.spec.ts
├── docs/                            # Documentación técnica de usuario
├── src/
│   ├── app/                         # Enrutamiento App Router de Next.js
│   │   ├── water-balance/           # Vista Balance Hídrico
│   │   ├── quality/                 # Vista perfiles de calidad de agua
│   │   ├── scenarios/               # Vista What-If escenarios
│   │   ├── map/                     # Vista GIS central
│   │   ├── nhits/                   # Pronóstico de demanda
│   │   ├── reports/                 # Vista Consola de Reportes SSPD
│   │   ├── stumpy/                  # Vista Matrix Profiles transitorios
│   │   ├── remote-control/          # Vista Tele-control de válvulas
│   │   └── watermain/               # Vista cortes de agua
│   ├── components/                  # Componentes SCADA compartidos (gauges, indicators, panels)
│   ├── features/                    # Lógica aislada de componentes específicos por módulo
│   ├── hooks/                       # React hooks de integración y fallbacks de contingencia
│   ├── lib/                         # Cliente de la API, configuración y estilos del mapa
│   ├── store/                       # Stores Zustand de sincronización GIS y UI
│   └── styles/                      # Estilos globales y tokens Tailwind CSS
├── playwright.config.ts             # Configuración de Playwright
├── package.json
└── tsconfig.json
```

---

## 8. Licencias y Dependencias de Terceros
El gemelo digital interactivo Aquality utiliza y respeta los siguientes licenciamientos:
1. **Análisis de cierres** ("Analizar un cierre", `/watermain`): la búsqueda de válvulas de aislamiento y la simulación corren en el backend (`src/api/services/shutdowns.py`, networkx y WNTR).
2. **MapLibre GL JS**: Distribuido bajo la licencia libre **BSD-3-Clause**, ofreciendo renderizado de mapas vectoriales por hardware de máximo rendimiento.
