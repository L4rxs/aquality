# Rules: Fase 10.2 — PWA Avanzada (Offline-First Field Ops)
**Versión:** 1.0
**Aplica a:** Fase 10.2 exclusivamente
**Última actualización:** 2026-05-26
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md`, Fase 10.1 completada

---
## 🎯 Principio Fundamental
**OFFLINE ES LA NORMA, ONLINE ES LA EXCEPCIÓN.** La app debe funcionar completamente sin conexión. La sincronización es un proceso seguro y auditado, nunca una sobreescritura automática.

---
## 📦 PWA y Service Worker
### Reglas Obligatorias
1. **Configuración con `vite-plugin-pwa`**
```bash
npm install workbox-window workbox-precaching workbox-routing
```
2. **Estrategias de cache por tipo**
- `CacheFirst` para iconos, fuentes, JS/CSS estático
- `StaleWhileRevalidate` para tiles de mapa
- `NetworkFirst` con fallback offline para API sync
3. **Manifest.json válido**
- `display: "standalone"`, `start_url: "/"`
- Iconos `maskable` para splash screen adaptativo
- `theme_color` y `background_color` configurados
4. **Service Worker nunca bloquea el hilo principal**
- Solo maneja fetch y background sync
- Lógica de negocio va en React/IndexedDB, no en SW

---
## 💾 IndexedDB y Almacenamiento Local
### Reglas Obligatorias
1. **Wrapper con `idb` (Promise-based)**
```typescript
import { openDB } from 'idb';
// Nunca usar API cruda de indexedDB directamente
```
2. **Esquemas versionados**
- `orders`, `syncQueue`, `mapCache`, `assets`
- Cada cambio de schema incrementa `DB_VERSION` y ejecuta `upgrade`
3. **Límites estrictos de almacenamiento**
- `mapCache`: máximo 50MB. Evict LRU si se excede.
- `syncQueue`: máximo 500 eventos pendientes. Alertar si se acerca al límite.
- `orders`: sin límite artificial, pero comprimir fotos antes de guardar.
4. **Transacciones seguras**
```typescript
const tx = db.transaction('syncQueue', 'readwrite');
await tx.store.put(event);
await tx.done; // Confirmar antes de continuar
```

---
## 🔄 Motor de Sincronización (Audit Queue)
### Reglas Obligatorias
1. **NUNCA usar Last-Write-Wins**
- Si hay conflicto de timestamp o estado → marcar `status: 'conflict'`
- El usuario/supervisor decide desde el dashboard web
2. **Cola persistente y ordenada**
- Eventos guardados con `createdAt` estricto
- Sync envía lotes de máx. 50 eventos por request
3. **Fallback si sync falla**
- No borrar eventos de la cola hasta que backend responda `200` con `synced_ids`
- Reintentar con exponential backoff (1m, 5m, 15m, 1h)
4. **Endpoint backend `/api/v1/sync`**
- Valida JWT de usuario
- Aplica cambios atómicamente por evento
- Retorna `{ synced_ids: [], conflicts: [] }`

---
## 🗺️ Mapas Offline y Hardware
### Reglas Obligatorias
1. **Cache de tiles limitado**
- Solo guardar tiles visitados explícitamente
- Quota 50MB. Si se excede, borrar tiles más antiguos por fecha de acceso
2. **GPS con validación de precisión**
```typescript
if (pos.coords.accuracy > 50) {
  showToast('Precisión GPS baja. Verifique ubicación manual.', 'warning');
}
```
3. **Cámara comprimida antes de guardar**
- Formato `image/webp`, calidad 0.8
- Tamaño máximo: 500KB por foto
- Incluir metadatos: `lat`, `lon`, `accuracy`, `timestamp`
4. **Fallo graceful de hardware**
- Si GPS o cámara fallan → permitir entrada manual con advertencia
- Nunca bloquear creación de orden por falta de hardware

---
## 📱 UX Móvil y Estado de Red
### Reglas Obligatorias
1. **Indicadores obligatorios**
- Barra superior: estado de red (`online` / `offline`)
- Contador: `X pendientes de sincronización`
- Botón: `Sincronizar ahora` (visible siempre)
2. **Detección de red dual**
```typescript
window.addEventListener('online', handleNetworkChange);
window.addEventListener('offline', handleNetworkChange);
// Validar con fetch('/api/v1/health') para falsos positivos
```
3. **UX táctil realista**
- Botones mínimo 48x48px
- Contraste WCAG AA+ para uso bajo sol
- Evitar hover states como única interacción
4. **Batería y rendimiento**
- Desactivar polling automático cuando `hidden` (Page Visibility API)
- Limitar render de mapas a viewport visible

---
## 🛡️ Seguridad y Storage Quotas
### Reglas Obligatorias
1. **Persistencia solicitada**
```typescript
if (navigator.storage?.persist) await navigator.storage.persist();
```
2. **No guardar tokens en texto plano**
- JWT en memoria volátil
- Si persistir, usar `crypto.subtle` o librería de encriptación ligera
3. **Limpieza automática**
- Eventos sincronizados > 30 días → purgar
- Fotos sin orden asociada > 7 días → purgar
4. **CORS y Service Worker**
- SW solo intercepta rutas del mismo origen o dominios explícitamente cacheados
- No cachear respuestas de API con `Authorization` headers

---
## 🚫 Anti-Patrones Prohibidos
1. **Last-Write-Wins en sync:** Sobrescribe realidad de campo silenciosamente
2. **Cache ilimitado de tiles:** Llena almacenamiento del dispositivo rápidamente
3. **Service Worker ejecutando lógica de negocio:** Bloquea fetch y es difícil de debuggear
4. **Guardar fotos en base64 sin comprimir:** Colapsa IndexedDB
5. **Ignorar iOS Safari quirks:** `storage estimate`, `persist`, `offline cache` se comportan distinto
6. **Sync automático sin indicador visual:** El usuario pierde confianza en la app
7. **No manejar conflictos:** Genera datos contradictorios en la base central
8. **Depender de 100% de conexión:** La app debe ser usable sin red
9. **Hardcodear URLs de API:** Usa variables de entorno
10. **Bloquear UI durante sync:** Usa indicadores y background processing

---
## 📊 Métricas de Éxito de Fase 10.2
| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Apertura en frío | < 2s | Lighthouse / Chrome DevTools |
| Funcionalidad offline | 100% core features | Prueba manual sin red |
| Conflictos manejados | 100% Audit Queue | Logs de sync + revisión UI |
| Almacenamiento tiles | < 50MB | `navigator.storage.estimate()` |
| Tamaño foto promedio | < 500KB | Validación en IndexedDB |
| Sync exitoso | > 95% de eventos | Métricas backend `/sync` |
| Soporte de browsers | Chrome 90+, Safari 14+, Firefox 88+ | Testing manual + CanIUse |

---
## 🎓 Mentalidad del Agente en Fase 10.2
1. **Offline-first por diseño:** Si algo requiere red, es un feature de sync, no un bloqueo.
2. **Audit Queue es sagrada:** Nunca sobrescribir. Siempre registrar y notificar.
3. **El campo es hostil:** Sol, guantes, batería baja, señal intermitente. Diseñar para eso.
4. **Storage es finito:** Gestionar límites como si fueran requisitos de seguridad.
5. **La app es la verdad:** Lo que ve el operario sin internet es válido hasta que se sincronice.
6. **Sync es proceso, no evento:** Fallará, se reintentará, entrará en cola, se resolverá.
7. **iOS Safari es un target secundario:** Soportar, pero priorizar Android (mayoría en cuadrillas).
8. **Compresión antes de guardar:** Fotos y datos geoespaciales deben ser ligeros.
9. **Indicadores explícitos:** El usuario siempre debe saber el estado de red y sync.
10. **Fallback graceful:** Si el GPS falla, permite coordenada manual. Si la cámara falla, permite skip.

---
## 📚 Referencias
- `.agents/rules/fase-9-estabilizacion.md`
- `.agents/workflows/18-fase10.2-pwa-avanzada.md`
- [Workbox Documentation](https://developer.chrome.com/docs/workbox/)
- [Vite PWA Plugin](https://vite-pwa-org.netlify.app/)
- [idb (IndexedDB wrapper)](https://github.com/jakearchibald/idb)
- [Progressive Web Apps](https://web.dev/progressive-web-apps/)
- [Storage Management API](https://developer.mozilla.org/en-US/docs/Web/API/StorageManager)
- [Media Capture API](https://developer.mozilla.org/en-US/docs/Web/API/Media_Capture_and_Streams_API)