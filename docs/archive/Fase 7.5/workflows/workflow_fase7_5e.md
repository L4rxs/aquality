# 🧪 Workflow: Fase 7.5e - Tests Aislados & Inmutabilidad SSPD
## Trigger
`/run-7.5e`
## Contexto
Ejecuta DESPUÉS de validar 7.5d. Este workflow aísla la suite de pruebas, elimina dependencias de credenciales reales, actualiza contratos legacy y garantiza inmutabilidad regulatoria.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Aislar `tests/conftest.py` y Actualizar Contratos Legacy
* Eliminar `admin123` y credenciales reales.
* Usar DB efímera (schema temporal o testcontainer).
* Crear usuarios de prueba con passwords aleatorios en fixtures.
* Mockear WNTR, NeuralForecast, Redis y llamadas externas en tests unitarios.
* **ACTUALIZAR TESTS F3/F4 POR BREAKING CHANGE 202:**
  * En `tests/test_calibracion.py` y `tests/test_escenarios.py`, cambiar asserts de estado:
    `assert res.status_code in (200, 201)` → `assert res.status_code == 202`
  * Validar que el JSON de respuesta contiene `task_id` y `status_url`.
  * Añadir prueba de polling básico: `GET /api/v1/tareas/{task_id}` retorna estado válido.

### 2. Inmutabilidad de Reportes SSPD
* En `src/api/tasks/report_tasks.py` o `sql/schema.sql`, añadir:
  * Campo `sha256_hash` (VARCHAR 64)
  * Campo `estado` (borrador, aprobado, bloqueado)
* Implementar trigger o lógica que impida `UPDATE/DELETE` cuando `estado='bloqueado'`.
* Generar test que verifique que modificación post-aprobación falla.

### 3. Prueba de Concurrencia `.inp`
* Añadir test que dispare 2 requests de calibración/escenario simultáneos.
* Verificar que lock PG o estado en BD evita corrupción.
* Asegurar que `pytest tests/ -v` pasa en <60s con 0 skips.

### 4. Validación
Ejecutar:
```bash
grep -r 'admin123\|CambiaEstaContrasena' tests/ && echo "FAIL: Credenciales en tests" || echo "PASS: Tests limpios"
grep -r 'sha256\|estado.*bloqueado\|inmutable' src/api/tasks/report_tasks.py sql/schema.sql
# Debe existir mecanismo de bloqueo
grep -r 'status_code == 202\|task_id' tests/test_calibracion.py tests/test_escenarios.py && echo "PASS: Tests legacy actualizados a contrato 202" || echo "FAIL: Tests legacy sin actualizar"
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -v --tb=short
# 104+ passing, 0 skips, <60s
```
## Output Esperado
* Archivos modificados: `tests/conftest.py`, `tests/test_calibracion.py`, `tests/test_escenarios.py`, `tests/test_fase*.py`, `src/api/tasks/report_tasks.py`, `sql/schema.sql`
* Tests aislados, contratos legacy migrados a 202, mocks estables, reportes inmutables, prueba de concurrencia passing.
* Validación bash retorna PASS en los 4 checks.