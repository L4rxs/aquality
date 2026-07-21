// Hook para conectar al WebSocket SCADA bidireccional
// Provee datos en tiempo real (alertas, comandos pendientes, última válvula operada)
// Implementa reconexión automática y estado de conexión

import { useState, useEffect, useRef, useCallback } from 'react';
import type { SCADAUpdateMessage } from 'src/types/hydraulic';
import { useUIStore } from 'src/store/uiStore';

const WS_BASE_URL = process.env.NEXT_PUBLIC_API_URL 
  ? process.env.NEXT_PUBLIC_API_URL.replace(/^http/, 'ws')
  : `ws://localhost:8000`;

interface UseWebSocketReturn {
  isConnected: boolean;
  isConnecting: boolean;
  lastMessage: SCADAUpdateMessage | null;
  error: string | null;
  reconnect: () => void;
}

export function useWebSocket(): UseWebSocketReturn {
  const [isConnected, setIsConnected] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [lastMessage, setLastMessage] = useState<SCADAUpdateMessage | null>(null);
  const [error, setError] = useState<string | null>(null);

  const municipioId = useUIStore((state) => state.municipioId);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountRef = useRef(true);

  const connect = useCallback(() => {
    if (!mountRef.current) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    setIsConnecting(true);
    setError(null);

    try {
      const wsUrl = `${WS_BASE_URL}/api/v1/scada/ws/${municipioId}`;
      const ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (!mountRef.current) {
          ws.close();
          return;
        }
        setIsConnected(true);
        setIsConnecting(false);
        setError(null);
        console.log(`[SCADA WS] Conectado (municipio=${municipioId})`);
      };

      ws.onmessage = (event) => {
        if (!mountRef.current) return;
        try {
          const data = JSON.parse(event.data) as SCADAUpdateMessage;
          if (data.tipo === 'scada_error') {
            console.error('[SCADA WS] Error remoto:', data.error);
            setError(data.error || 'Error remoto');
          } else {
            setLastMessage(data);
          }
        } catch (err) {
          console.error('[SCADA WS] Error parseando mensaje:', err);
        }
      };

      ws.onclose = (event) => {
        if (!mountRef.current) return;
        setIsConnected(false);
        setIsConnecting(false);
        console.log(`[SCADA WS] Desconectado: code=${event.code}`);

        // Reconexión automática tras 5 segundos
        reconnectTimeoutRef.current = setTimeout(() => {
          if (mountRef.current) {
            console.log('[SCADA WS] Intentando reconectar...');
            connect();
          }
        }, 5000);
      };

      ws.onerror = () => {
        if (!mountRef.current) return;
        setIsConnected(false);
        setIsConnecting(false);
        setError('Error de conexión WebSocket');
        console.error('[SCADA WS] Error de red');
      };

      wsRef.current = ws;
    } catch (err) {
      if (!mountRef.current) return;
      setIsConnecting(false);
      setError(err instanceof Error ? err.message : 'Error al conectar');
    }
  }, [municipioId]);

  useEffect(() => {
    mountRef.current = true;
    connect();

    return () => {
      mountRef.current = false;
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  return {
    isConnected,
    isConnecting,
    lastMessage,
    error,
    reconnect: connect,
  };
}
