# Blue360 Platform — Frontend Application

## 1. Descripción del Proyecto
**Blue360 Platform** es la cabina de control virtual y gemelo digital hidráulico para la red de agua potable del municipio de **Cereté, Córdoba, Colombia**. Diseñado bajo estándares SCADA profesionales y una arquitectura orientada a la resiliencia en tiempo real, permite la supervisión física, inferencia analítica (demanda horaria) y simulación asíncrona de maniobras operacionales de red.

---

## 2. Stack Tecnológico
La aplicación está construida sobre las siguientes tecnologías premium de frontend:
- **Framework Principal**: [Next.js 16.x (Turbopack)](https://nextjs.org) con App Router y Server Components.
- **Estilos**: [Tailwind CSS v4](https://tailwindcss.com) ofreciendo una estética oscura de vidriomorfismo y contrastes de neón SCADA.
- **GIS e Interactividad Geográfica**: [MapLibre GL JS 5.x](https://maplibre.org) con data-driven styling y capas vectoriales MVT de Martin.
- **Gráficos de Telemetría**: [Apache ECharts 6.x](https://echarts.apache.org) utilizando el motor acelerado por GPU **Canvas Renderer** para navegación fluida a 60 FPS estables.
- **Gestor de Estado**: [Zustand 5.x](https://github.com/pmndrs/zustand) dividiendo estados geográficos de referencias de instancias reactivas.
- **Simulador Hidráulico Local**: [epanet-js (WASM)](https://github.com/epanet-js/epanet-js) integrando el motor de cálculo nativo de EPANET compilado a WebAssembly en el navegador.
- **Cola de Datos**: [TanStack Query 5.x (React Query)](https://tanstack.com/query) para consumo asíncrono y polling adaptativo.
- **Framework de Testing**: [Playwright 1.x](https://playwright.dev) para validación de flujos de extremo a extremo.

---

## 3. Requisitos Previos
Antes de levantar el frontend, asegúrese de contar con:
- **Node.js**: Versión `20.x` o superior.
- **Docker** y **Docker Compose**: Para ejecutar la API central de BlueMetrics y el servidor de teselas Martin.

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
# URL de la API del Gemelo Digital (FastAPI de BlueMetrics)
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1

# URL de exposición del Servidor MVT Martin
NEXT_PUBLIC_MARTIN_URL=http://localhost:3001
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
frontend/blue360platform/
├── e2e/                             # Especificaciones de pruebas E2E de Playwright
│   └── blue360.spec.ts
├── docs/                            # Documentación técnica de usuario (BLUE360_USO.md)
├── src/
│   ├── app/                         # Enrutamiento App Router de Next.js
│   │   ├── balance/                 # Vista Balance Hídrico
│   │   ├── calidad/                 # Vista perfiles de calidad de agua
│   │   ├── escenarios/              # Vista What-If escenarios
│   │   ├── mapa/                    # Vista GIS central
│   │   ├── nhits/                   # Vista demanda N-HiTS
│   │   ├── reportes/                # Vista Consola de Reportes SSPD
│   │   ├── stumpy/                  # Vista Matrix Profiles transitorios
│   │   ├── telecontrol/             # Vista Tele-control de válvulas
│   │   └── watermain/               # Vista cortes de agua
│   ├── components/                  # Componentes SCADA compartidos (gauges, indicators, panels)
│   ├── features/                    # Lógica aislada de componentes específicos por módulo
│   ├── hooks/                       # React hooks de integración y fallbacks de contingencia
│   ├── lib/                         # Clientes Axios, API de red y lógica de simulación WASM
│   ├── store/                       # Stores Zustand de sincronización GIS y UI
│   └── styles/                      # Estilos globales y tokens Tailwind CSS
├── playwright.config.ts             # Configuración de Playwright
├── package.json
└── tsconfig.json
```

---

## 8. Licencias y Dependencias de Terceros
El gemelo digital interactivo Blue360 utiliza y respeta los siguientes licenciamientos:
1. **epanet-js (Motor WASM)**: Distribuido bajo la licencia **FSL-1.1-MIT** (Functional Source License con transición a MIT), permitiendo su uso e integración en motores locales.
2. **Watermain Shutdown & Simulación de Red**: Integrado conceptualmente a partir de la API de **AGPL-3.0** (GNU Affero General Public License) para motores de análisis de vulnerabilidad.
3. **MapLibre GL JS**: Distribuido bajo la licencia libre **BSD-3-Clause**, ofreciendo renderizado de mapas vectoriales por hardware de máximo rendimiento.
