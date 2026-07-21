import { useState, useEffect, useCallback, useRef } from 'react';
import type { ModelModification, SimulationResult } from '../lib/wasm/epanet-wrapper';

interface UseWasmSimulationProps {
  modelInp: string;
  enabled?: boolean;
  onFallback?: (reason: string) => void;
}

interface UseWasmSimulationResult {
  isReady: boolean;
  isSimulating: boolean;
  simulate: (modifications?: ModelModification[]) => Promise<{ source: 'wasm' | 'backend', data: SimulationResult }>;
  source: 'wasm' | 'backend' | null;
  wasmEnabled: boolean;
  setWasmEnabled: (enabled: boolean) => void;
}

// Fallback api mock structure based on the docs
const simulateBackend = async (modifications: ModelModification[]): Promise<SimulationResult> => {
  const response = await fetch('/api/v1/simulaciones/manual', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ modifications })
  });
  
  if (!response.ok) {
    throw new Error(`Backend simulation failed: ${response.statusText}`);
  }
  
  return await response.json();
};

export function useWasmSimulation({ modelInp, enabled = true, onFallback }: UseWasmSimulationProps): UseWasmSimulationResult {
  const [isReady, setIsReady] = useState(false);
  const [isSimulating, setIsSimulating] = useState(false);
  const [source, setSource] = useState<'wasm' | 'backend' | null>(null);
  const [wasmEnabled, setWasmEnabledState] = useState(() => {
    return localStorage.getItem('wasmEnabled') !== 'false' && enabled;
  });
  
  const workerRef = useRef<Worker | null>(null);
  
  const setWasmEnabled = useCallback((value: boolean) => {
    setWasmEnabledState(value);
    localStorage.setItem('wasmEnabled', String(value));
  }, []);

  useEffect(() => {
    if (!wasmEnabled || !modelInp) {
      setIsReady(false);
      return;
    }

    const worker = new Worker(new URL('../lib/wasm/epanet-worker.ts', import.meta.url), { type: 'module' });
    workerRef.current = worker;

    worker.onmessage = (event) => {
      if (event.data.type === 'READY') {
        setIsReady(true);
      } else if (event.data.type === 'ERROR') {
        console.error('Worker error:', event.data.message);
        setIsReady(false);
        if (onFallback) onFallback(`Worker failed to initialize: ${event.data.message}`);
      }
    };

    worker.onerror = (error) => {
      console.error('Worker error:', error.message);
      setIsReady(false);
      if (onFallback) onFallback(`Worker error: ${error.message}`);
    };

    worker.postMessage({ type: 'INIT', modelInp });

    return () => {
      worker.postMessage({ type: 'TERMINATE' });
      worker.terminate();
      workerRef.current = null;
      setIsReady(false);
    };
  }, [modelInp, wasmEnabled, onFallback]);

  const simulate = useCallback(async (modifications: ModelModification[] = []) => {
    setIsSimulating(true);
    
    try {
      if (wasmEnabled && isReady && workerRef.current) {
        setSource('wasm');
        
        return await new Promise<{ source: 'wasm' | 'backend', data: SimulationResult }>((resolve, reject) => {
          const worker = workerRef.current!;
          
          const handleMessage = (event: MessageEvent) => {
            if (event.data.type === 'RESULT') {
              worker.removeEventListener('message', handleMessage);
              resolve({ source: 'wasm' as const, data: event.data.data });
            } else if (event.data.type === 'ERROR') {
              worker.removeEventListener('message', handleMessage);
              reject(new Error(event.data.message));
            }
          };
          
          worker.addEventListener('message', handleMessage);
          worker.postMessage({ type: 'SIMULATE', modifications });
        });
      } else {
        throw new Error('WASM not ready or disabled');
      }
    } catch (error) {
      console.warn('WASM simulation failed, falling back to backend:', error);
      if (onFallback) onFallback(error instanceof Error ? error.message : String(error));
      
      setSource('backend');
      const data = await simulateBackend(modifications);
      return { source: 'backend' as const, data };
    } finally {
      setIsSimulating(false);
    }
  }, [wasmEnabled, isReady, onFallback]);

  return {
    isReady,
    isSimulating,
    simulate,
    source,
    wasmEnabled,
    setWasmEnabled
  };
}
