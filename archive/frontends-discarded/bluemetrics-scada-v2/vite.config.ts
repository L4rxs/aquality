import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

// Configuración de Vite para el HMI SCADA de BlueMetrics v2
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      // Proxy a la API FastAPI del backend
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // Proxy a Martin MVT (evita problemas de CORS)
      '/tiles': {
        target: 'http://localhost:3001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/tiles/, ''),
      },
    },
  },
  build: {
    chunkSizeWarningLimit: 500,
    rollupOptions: {
      output: {
        // Separar librerías grandes en chunks independientes (R15)
        manualChunks(id: string) {
          if (id.includes('mapbox-gl')) return 'mapbox';
          if (id.includes('node_modules/react') || id.includes('react-dom') || id.includes('react-router-dom') || id.includes('zustand') || id.includes('axios') || id.includes('framer-motion') || id.includes('lucide-react')) return 'vendor';
          return undefined;
        },
      },
    },
  },
})
