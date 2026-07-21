import { getDB } from './db/local-db';
import type { SyncEvent } from './db/local-db';

export async function queueSyncEvent(type: string, payload: any): Promise<string> {
  const db = await getDB();
  const tx = db.transaction('syncQueue', 'readwrite');
  
  const eventId = crypto.randomUUID();
  const event: SyncEvent = {
    id: eventId,
    timestamp: Date.now(),
    type,
    payload,
    status: 'pending'
  };
  
  await tx.objectStore('syncQueue').put(event);
  await tx.done;
  
  return eventId;
}

export async function triggerSync(token: string): Promise<{ synced: number, conflicts: number }> {
  const db = await getDB();
  const queueStore = db.transaction('syncQueue', 'readonly').objectStore('syncQueue');
  const index = queueStore.index('by-status');
  
  let pendingEvents = await index.getAll('pending');
  if (pendingEvents.length === 0) return { synced: 0, conflicts: 0 };
  
  // Limitar a lotes de 50
  pendingEvents = pendingEvents.slice(0, 50);
  
  try {
    const response = await fetch('/api/v1/sync', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify({ events: pendingEvents })
    });
    
    if (!response.ok) {
      throw new Error(`Sync failed: ${response.status}`);
    }
    
    const result = await response.json();
    
    const tx = db.transaction('syncQueue', 'readwrite');
    const store = tx.objectStore('syncQueue');
    
    for (const id of result.synced_ids || []) {
      const event = await store.get(id);
      if (event) {
        event.status = 'synced';
        await store.put(event);
      }
    }
    
    for (const id of result.conflicts || []) {
      const event = await store.get(id);
      if (event) {
        event.status = 'conflict';
        await store.put(event);
      }
    }
    
    await tx.done;
    
    return {
      synced: result.synced_ids?.length || 0,
      conflicts: result.conflicts?.length || 0
    };
  } catch (error) {
    console.error('Error triggering sync:', error);
    throw error;
  }
}
