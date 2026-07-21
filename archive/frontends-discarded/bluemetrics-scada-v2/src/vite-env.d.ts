/// <reference types="vite/client" />

// Declaración de variables de entorno para el HMI SCADA
interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  readonly VITE_MARTIN_URL: string;
  readonly VITE_GRAFANA_URL?: string;
  readonly VITE_SCADA_WS_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
