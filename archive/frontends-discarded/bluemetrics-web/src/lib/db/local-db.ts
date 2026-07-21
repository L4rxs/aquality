import { openDB } from 'idb';
import type { IDBPDatabase, DBSchema } from 'idb';

export interface WorkOrder { 
  id: string; 
  type: string; 
  status: 'pending' | 'completed' | 'in_progress'; 
  nodeId?: string; 
  location: [number, number]; 
  photos?: string[]; 
  createdAt: number; 
  synced: boolean; 
}

export interface SyncEvent {
  id: string;
  timestamp: number;
  type: string;
  payload: any;
  status: 'pending' | 'syncing' | 'conflict' | 'synced';
}

interface BlueMetricsDB extends DBSchema {
  orders: {
    key: string;
    value: WorkOrder;
  };
  syncQueue: {
    key: string;
    value: SyncEvent;
    indexes: { 'by-status': string };
  };
  mapCache: {
    key: string;
    value: { id: string; blob: Blob; timestamp: number; size: number };
    indexes: { 'by-timestamp': number };
  };
  assets: {
    key: string;
    value: any;
  };
}

const DB_NAME = 'bluemetrics-field-db';
const DB_VERSION = 1;
const MAP_CACHE_LIMIT = 50 * 1024 * 1024; // 50MB

let dbPromise: Promise<IDBPDatabase<BlueMetricsDB>> | null = null;

export function getDB() {
  if (!dbPromise) {
    dbPromise = openDB<BlueMetricsDB>(DB_NAME, DB_VERSION, {
      upgrade(db) {
        if (!db.objectStoreNames.contains('orders')) {
          db.createObjectStore('orders', { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains('syncQueue')) {
          const syncStore = db.createObjectStore('syncQueue', { keyPath: 'id' });
          syncStore.createIndex('by-status', 'status');
        }
        if (!db.objectStoreNames.contains('mapCache')) {
          const mapStore = db.createObjectStore('mapCache', { keyPath: 'id' });
          mapStore.createIndex('by-timestamp', 'timestamp');
        }
        if (!db.objectStoreNames.contains('assets')) {
          db.createObjectStore('assets', { keyPath: 'id' });
        }
      },
    });
  }
  return dbPromise;
}

// Utility to enforce 50MB limit on mapCache via LRU eviction
export async function enforceMapCacheLimit() {
  const db = await getDB();
  const tx = db.transaction('mapCache', 'readwrite');
  const store = tx.objectStore('mapCache');
  
  let allItems = await store.getAll();
  let totalSize = allItems.reduce((acc, item) => acc + (item.size || 0), 0);
  
  if (totalSize > MAP_CACHE_LIMIT) {
    // Sort by oldest (LRU)
    allItems.sort((a, b) => a.timestamp - b.timestamp);
    
    for (const item of allItems) {
      await store.delete(item.id);
      totalSize -= (item.size || 0);
      if (totalSize <= MAP_CACHE_LIMIT) break;
    }
  }
  
  await tx.done;
}
