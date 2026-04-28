# Workflow: Orquestador Fase 3 (Calibración Automática)

## Descripción
Manager workflow que coordina la Fase 3, dividida en 3 pasos manejables para evitar exceder la ventana de contexto de Google Anti-Gravity (límite ~12,000 chars).

## Trigger
`/start-fase3`

---

## ⚙️ STEPS (Ejecutar secuencialmente)

### STEP 1: Análisis y Entorno
* Lee `src/api/app/main.py` completo.
* Lee `src/api/app/routers/red.py` (patrón de código existente).
* Lee `src/api/app/core/database.py` (confirmar `SessionLocal` síncrono).
* Lee `src/api/app/core/config.py` (verificar rutas `INP_BACKUP_DIR`, `INP_ACTIVA_DIR` existen).
* **Genera archivo `00-analisis-fase3.md` con:**
  * Endpoints existentes (debe mostrar `/api/v1/*`, `/health`).
  * Patrón de código detectado (`SessionLocal` + `text()` + return dict).
  * Tablas BD disponibles (`\dt` en PostgreSQL).
  * Estructura de carpetas ACTUAL.
  * Rutas `.inp` detectadas (`find /gemelo-hidraulico -name "*.inp"`).

### STEP 2: Ejecutar Fase 3A (Router Calibración Upload)
* **Dile al usuario:** *"Iniciando Fase 3A - Router de Calibración"*
* **Luego escribe:** `/run-3a`
* **El orquestador PAUSA aquí y espera resultado del sub-workflow.**
* **Validación:** Verificar que `src/api/routers/calibration.py` fue creado.
* **Validación:** Verificar que `main.py` incluye el import de calibration router.

### STEP 3: Ejecutar Fase 3B (Pipeline Celery + SQL)
* Una vez validada 3A (`calibration.py` funcional):
* **Dile al usuario:** *"Iniciando Fase 3B - Pipeline de Calibración"*
* **Luego escribe:** `/run-3b`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `security.py` creado, dependencias instaladas.
* **Validación:** `auth.py` creado, endpoints protegidos, tests pasando.

### STEP 4: Ejecutar Fase 3C (Validación Final + Seed)
* Una vez validada 3B (security funciona):
* **Dile al usuario:** *"Iniciando Fase 3C - Validación y Datos Semilla"*
* **Luego escribe:** `/run-3c`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `auth.py` creado, endpoints protegidos, tests pasando.

---

## 🥇 Reglas de Oro para el Agente
* **NUNCA** saltar al siguiente STEP sin validar el anterior.
* **Si un sub-workflow falla:** NO ejecutar el siguiente, reportar error de inmediato.
* **Generar artifact al final:** Crear un reporte `03-fase3-resumen.md`.