/**
 * Web Worker para ejecutar simulaciones EPANET en background
 * No bloquea el main thread de React
 */

import { EpanetWrapper } from './epanet-wrapper';
import type { ModelModification } from './epanet-wrapper';

// Tipos de mensajes
interface WorkerMessage {
  type: 'INIT' | 'SIMULATE' | 'TERMINATE';
  modelInp?: string;
  modifications?: ModelModification[];
}

// Instancia del wrapper (una por worker)
const wrapper = new EpanetWrapper();

// Handler de mensajes del main thread
self.onmessage = async (event: MessageEvent<WorkerMessage>) => {
  const { type, modelInp, modifications } = event.data;

  try {
    switch (type) {
      case 'INIT':
        if (!modelInp) {
          throw new Error('Model input is required for INIT');
        }
        await wrapper.initialize(modelInp);
        self.postMessage({ type: 'READY' });
        break;

      case 'SIMULATE':
        const result = await wrapper.simulate(modifications || []);
        self.postMessage({ type: 'RESULT', data: result });
        break;

      case 'TERMINATE':
        wrapper.dispose();
        self.close();
        break;
        
      default:
        console.warn('Unknown message type:', type);
    }
  } catch (error) {
    self.postMessage({
      type: 'ERROR',
      message: error instanceof Error ? error.message : String(error)
    });
  }
};
