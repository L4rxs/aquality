import { useState, useEffect } from 'react';
import { triggerSync } from '../lib/sync-engine';
import { getDB } from '../lib/db/local-db';

export function NetworkStatus() {
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [pendingCount, setPendingCount] = useState(0);
  const [isSyncing, setIsSyncing] = useState(false);

  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    // Initial check
    const checkQueue = async () => {
      try {
        const db = await getDB();
        const tx = db.transaction('syncQueue', 'readonly');
        const count = await tx.objectStore('syncQueue').index('by-status').count('pending');
        setPendingCount(count);
      } catch (err) {
        console.error("Error reading syncQueue:", err);
      }
    };
    
    checkQueue();

    // Poll the indexedDB for pending events every 5 seconds
    const interval = setInterval(checkQueue, 5000);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
      clearInterval(interval);
    };
  }, []);

  const handleManualSync = async () => {
    if (!isOnline) {
      alert('Debe tener conexión para sincronizar.');
      return;
    }
    
    setIsSyncing(true);
    try {
      const token = localStorage.getItem('access_token') || 'mock-token';
      const result = await triggerSync(token);
      alert(`Sincronización completada. Éxito: ${result.synced}, Conflictos: ${result.conflicts}`);
      setPendingCount(prev => Math.max(0, prev - (result.synced + result.conflicts)));
    } catch (err) {
      console.error(err);
      alert('Error en la sincronización. Intente más tarde.');
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="fixed top-0 left-0 right-0 z-50 flex items-center justify-between px-4 py-2 text-sm shadow-md transition-colors duration-300" 
         style={{ backgroundColor: isOnline ? '#e6fffa' : '#fff5f5', color: isOnline ? '#234e52' : '#742a2a' }}>
      
      <div className="flex items-center gap-2 font-semibold">
        {isOnline ? (
          <span>✅ Conectado</span>
        ) : (
          <span>📡 Offline - Cambios locales</span>
        )}
      </div>

      <div className="flex items-center gap-4">
        {pendingCount > 0 && (
          <span className="font-medium animate-pulse">
            🔄 {pendingCount} pendiente{pendingCount !== 1 ? 's' : ''}
          </span>
        )}
        
        <button 
          onClick={handleManualSync}
          disabled={!isOnline || isSyncing || pendingCount === 0}
          className={`px-4 py-2 min-w-[48px] min-h-[48px] rounded-md font-bold text-white transition-opacity ${
            (!isOnline || pendingCount === 0 || isSyncing) ? 'bg-gray-400 cursor-not-allowed opacity-50' : 'bg-[#005f73] hover:bg-[#0a9396] active:scale-95'
          }`}
        >
          {isSyncing ? 'Sincronizando...' : 'Sincronizar ahora'}
        </button>
      </div>
    </div>
  );
}
