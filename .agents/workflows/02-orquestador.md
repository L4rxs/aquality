# Workflow: Orquestador Fase 2 (Auth & API)

## Description
Manager workflow que coordina la Fase 2 dividiéndola en 3 pasos manejables para evitar exceder la ventana de contexto de Antigravity (límite 12,000 chars).

## Trigger
`/start-fase2`

## STEPS (Ejecutar secuencialmente)

### STEP 1: Análisis y Entorno
- Lee `src/api/app/main.py` completo.
- Lee `src/api/app/routers/simulation.py` (patrón de código existente).
- Revisa `src/api/app/core/database.py` (confirmar SessionLocal síncrono).
- Genera archivo `00-analisis-fase2.md` con:
  - Endpoints existentes (debe mostrar /api/v1/municipios/*, /health)
  - Patrón de código detectado (SessionLocal + text() + return dict)
  - Tablas BD disponibles (\\dt en PostgreSQL)
  - Estructura de carpetas actual

### STEP 2: Ejecutar Fase 2A (Rutas Públicas)
- **Dile al usuario:** "Iniciando Fase 2A - Rutas Red y Alertas"
- **Luego escribe:** `/run-2a`
- **El orquestador PAUSA aquí y espera resultado del sub-workflow**
- **Validación:** Revisar que red.py y alertas.py fueron creados

### STEP 3: Ejecutar Fase 2B (Seguridad Core)
- **Una vez validada 2A (red/alertas funcionan):**
- **Dile al usuario:** "Iniciando Fase 2B - Seguridad JWT"
- **Luego escribe:** `/run-2b`
- **El orquestador PAUSA aquí y espera resultado**
- **Validación:** security.py creado, dependencias instaladas

### STEP 4: Ejecutar Fase 2C (Auth y Protección)
- **Una vez validada 2B (security funciona):**
- **Dile al usuario:** "Iniciando Fase 2C - Auth y Protección"
- **Luego escribe:** `/run-2c`
- **El orquestador PAUSA aquí y espera resultado final**
- **Validación:** auth.py creado, endpoints protegidos, tests pasando

## REGLAS DE ORO PARA EL AGENTE
- NUNCA saltarse al siguiente STEP sin validar el anterior
- Si un sub-workflow falla: NO ejecutar el siguiente, reportar error
- Generar artifact al final: `02-fase2-resumen.md`
