# 🚦 Workflow: Fase 7.5f - Gate Final & Validación Pre-Fase 8
## Trigger
`/run-7.5f`
## Contexto
Ejecuta DESPUÉS de validar 7.5e. Este workflow verifica que todos los criterios críticos están cumplidos antes de merge o inicio de Fase 8.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Preparar Script de Gate
* Asegurar que `scripts/validate_phase_7_5_gate.sh` existe y tiene permisos `+x`.
* Verificar que escanea RBAC, CORS, Celery, lock PG, telemetría, FKs, healthcheck, logs, tests, inmutabilidad y Docker.

### 2. Ejecutar Validación Automatizada
* Ejecutar: `./scripts/validate_phase_7_5_gate.sh`
* Si hay `FAIL`, identificar criterio, corregir archivo correspondiente y volver a ejecutar.
* No marcar fase como completa hasta obtener: `✅ GATE APROBADO: 0 FAIL`.

### 3. Ejecutar Suite Completa
* Ejecutar: `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -v --tb=short`
* Verificar 104+ passing, 0 regressions F3-F7, <60s.

### 4. Generar Artifact Final
* Crear `07.5-fase7.5-resumen.md` con:
  * Checklist de gate completado
  * Diffs aplicados por módulo
  * Métricas finales (tests, health, telemetría idempotente, lock PG, tareas_async)
  * Firma de cierre y recomendación para Fase 8

### 5. Validación
Ejecutar:
```bash
./scripts/validate_phase_7_5_gate.sh
# Salida esperada: ✅ GATE APROBADO: Sistema listo para merge a main o inicio de Fase 8.
echo "=== FASE 7.5 COMPLETADA ==="
```
## Output Esperado
* Script de gate ejecutado exitosamente (exit 0).
* Suite pytest 104+ passing, zero regressions.
* Artifact `07.5-fase7.5-resumen.md` generado.
* Commit listo: `feat: phase 7.5 hardening complete — gate approved, ready for phase 8`