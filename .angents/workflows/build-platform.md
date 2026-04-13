# Workflow: Build Complete BlueMetrics Platform from Hydraulic Twin MVP

## Description
Ejecuta la construcción completa de la plataforma BlueMetrics partiendo del Gemelo Digital Hidráulico (MVP) existente, siguiendo la guía maestra paso a paso.

## Trigger
`/build-bluemetrics-platform`

## Context Files Required
- `@README.md` (MVP actual en raíz)
- `@docs/GUIA_COMPLETA_BLUEMETRICS.md` (Guía objetivo)

---

## STEPS (Fases de Ejecución)

### 🔍 STEP 1: Context Loading & Analysis
**Mode:** Planning  
**Duration Estimado:** 5-10 minutos  
**Tools:** File reader, Code explorer

**Actions:**
1. Leer `README.md` completamente
   - Extraer arquitectura actual
   - Listar features implementados
   - Identificar tecnologías y versiones
   
2. Explorar estructura de carpetas
   - Listar archivos en `scripts/` (código fuente)
   - Revisar `sql/` (esquemas BD)
   - Inspeccionar `grafana/` (dashboards existentes)
   - Checar `epanet/` (configuraciones simulación)
   
3. Leer `docs/GUIA_COMPLETA_BLUEMETRICS.md`
   - Extraer todos los requisitos
   - Identificar nuevas funcionalidades
   - Documentar arquitectura objetivo

4. Generar análisis comparativo
   - Matriz: Feature | Estado MVP | Estado Requerido | Gap
   - Priorizar gaps por impacto/esfuerzo

**Output Artifact:** `01-context-analysis.md`

**Validation Checkpoint:**
- [ ] Ambos documentos leídos exitosamente
- [ ] Estructura de carpetas mapeada
- [ ] Gap analysis generado
- [ ] Human approval antes de continuar

---

### 📋 STEP 2: Implementation Planning
**Mode:** Planning  
**Duration:** 10-15 minutos

**Actions:**
1. Crear roadmap detallado
   - Fases (5-8 fases recomendadas)
   - Tareas por fase
   - Dependencias entre tareas
   - Estimación de esfuerzo (archivos a crear/modificar)

2. Identificar archivos a modificar
   - Lista: `scripts/existente.py` → qué cambiar
   - Lista: archivos NUEVOS a crear
   - Lista: configuraciones a actualizar

3. Plan de testing
   - Qué testear por fase
   - Qué regression tests correr
   - Criteria de "done" por tarea

4. Risk assessment
   - Riesgos técnicos (ej: breaking changes en EPANET)
   - Riesgos de integración (ej: Grafana datasource changes)
   - Mitigaciones para cada riesgo

**Output Artifact:** `02-implementation-plan.md`

**Validation Checkpoint:**
- [ ] Plan revisado por humano
- [ ] Prioridades confirmadas
- [ ] Riesgos aceptados/mitigados
- [ ] GO para ejecutar

---

### 🛠️ STEP 3: Execute Phase-by-Phase (LOOP PRINCIPAL)
**Mode:** Autonomous (con approval gates)  
**Duration:** Variable (2-6 horas total estimado)

**Para cada fase del plan:**

#### 3.A - Pre-Phase Setup
```
Leer sección específica de GUIA_COMPLETA_BLUEMETRICS.md
Identificar archivos target en scripts/, sql/, grafana/, etc.
Verificar dependencias instaladas (requirements.txt)
Crear backup de archivos a modificar (si aplica)
```

#### 3.B - Implementation
```
Seguir instrucciones de la guía al pie de la letra:
- Crear nuevos archivos en carpetas correctas
- Modificar existentes preservando compatibilidad
- Mantener estilo de código del MVP
- Agregar docstrings y comentarios
```

#### 3.C - Testing
```
Ejecutar:
- pytest (unit tests)
- Integration tests (si aplican)
- Manual verification checklist
- Regression check (MVP still works?)
```

#### 3.D - Documentation
```
Generar artifact de fase:
- Qué se hizo
- Archivos cambiados (diff summary)
- Tests results (pass/fail)
- Issues encontrados y resueltos
- Screenshots si aplica (Grafana dashboards, etc.)
```

#### 3.E - Approval Gate
```
Pausar y esperar:
- Humano revisa artifact
- Aprobar / Solicitar cambios / Rechazar
- Solo continuar a siguiente fase si aprobado
```

**Output por fase:** `03-phase-X-completion.md`

**Fases típicas (ajustar según tu guía):**
- Phase 1: Database enhancement (sql/)
- Phase 2: API backend core (scripts/api/)
- Phase 3: EPANET integration improvements (epanet/, scripts/simulation/)
- Phase 4: Data processing pipelines (scripts/processing/)
- Phase 5: Grafana dashboards advanced (grafana/dashboards/)
- Phase 6: Reporting & export (output/, scripts/reports/)
- Phase 7: Platform features (auth, notifications, users, etc.)
- Phase 8: Testing & documentation final

---

### ✅ STEP 4: Integration Testing Suite
**Mode:** Autonomous  
**Duration:** 30-60 minutos

**Test Categories:**

**Unit Tests:**
```bash
pytest scripts/ -v --cov=scripts --cov-report=html
```
- Todos los módulos nuevos cubiertos
- Mínimo 80% coverage
- Sin tests rotos del MVP

**Integration Tests:**
- API endpoints responden correctamente
- BD operaciones CRUD funcionan
- EPANET simulations ejecutan sin error
- Grafana dashboards cargan datos

**End-to-End Tests:**
- Flujo completo: Simulación → Almacenamiento → Visualización
- Exportación de reportes funciona
- Usuarios pueden interactuar con sistema

**Regression Tests:**
- Todo lo que funcionaba en MVP sigue funcionando
- Sin breaking changes no documentados
- Performance sin degradación >20%

**Output Artifact:** `04-test-results-full.json` + `coverage-html/`

---

### 📚 STEP 5: Documentation & Cleanup
**Mode:** Autonomous  
**Duration:** 20-30 minutos

**Deliverables:**

1. **README.md Actualizado**
   - Nueva feature list completa
   - Arquitectura actualizada diagrama
   - Instrucciones de setup/install
   - Changelog desde MVP

2. **Documentación Técnica**
   - `docs/API-ENDPOINTS.md` (si hay API)
   - `docs/DATABASE-SCHEMA.md` (esquemas actualizados)
   - `docs/DEPLOYMENT-GUIDE.md` (cómo desplegar)
   - `docs/MIGRATION-GUIDE.md` (MVP → Platform)

3. **Code Documentation**
   - Docstrings en todos los módulos nuevos
   - Type hints completos
   - Examples en docstrings (uso básico)

4. **Cleanup**
   - Remover debug prints
   - Limpiar tmp/ (archivos temporales)
   - Verificar imports no usados
   - Formatear código (black/autopep8 si aplica)

**Output Artifact:** `05-documentation-package.zip` (o lista de archivos)

---

### 🎯 STEP 6: Final Validation & Sign-off
**Mode:** Planning (human review required)  
**Duration:** 15-30 minutos

**Final Checklist vs GUIA_COMPLETA_BLUEMETRICS.md:**

**Feature Completeness:**
- [ ] Cada requisito de la guía implementado
- [ ] Cada módulo creado/modificado correctamente
- [ ] Configuraciones actualizadas

**Quality Gates:**
- [ ] Todos los tests pasando
- [ ] Coverage >80%
- [ ] Zero critical bugs
- [ ] Code review passed (auto-review + humano)

**Documentation:**
- [ ] README actualizado
- [ ] API docs generadas
- [ ] Deployment guide listo
- [ ] Migration guide claro

**Operational Readiness:**
- [ ] Sistema puede iniciarse sin errores
- [ ] Simulaciones de prueba ejecutan OK
- [ ] Grafana dashboards visibles
- [ ] Performance acceptable

**Output Artifact:** `06-final-validation-report.md`

**Human Decision Point:**
- ✅ **APROBAR** → Plataforma completa, lista para staging/prod
- ⚠️ **APROBAR CON OBSERVACIONES** → Funcional pero hay mejoras pendientes
- ❌ **RECHAZAR** → Issues críticos, requiere más trabajo

---

## ERROR HANDLING & RECOVERY

### Common Errors:

**Error: Document not found (`@README.md` or `@docs/...`)**
```
Action: STOP workflow immediately
Log: "CRITICAL: Context file missing"
Recovery: Alert user to verify file exists in correct location
Resume: Only when file is confirmed present
```

**Error: Test failure in phase**
```
Action: Pause current phase
Log: Test output with failure details
Auto-fix attempt: If simple fix (syntax, import) → fix and retry
If complex failure → Generate artifact with diagnosis → Request human input
Resume: After fix approved or workaround accepted
```

**Error: Dependency installation fails**
```
Action: Log warning, continue if non-critical
Check: Is this dependency required for current phase?
If yes → Stop, suggest alternative package or version
If no → Mark as technical debt, continue
Document: In issues-found.md for later resolution
```

**Error: Breaking change detected (MVP functionality broken)**
```
Action: IMMEDIATE STOP
Log: What broke, where, why
Auto-action: Git diff to identify problematic commit
Recovery: Propose revert or fix
Require: Explicit human approval before continuing
Priority: BLOCKER until resolved
```

---

## SUCCESS METRICS (KPIs del Workflow)

**Completion:**
- 100% of guide requirements addressed (tracked in final validation)
- All phases executed without critical errors
- All artifacts generated and reviewed

**Quality:**
- Test pass rate >95%
- Code coverage >80%
- Zero known critical bugs
- Documentation completeness >90%

**Efficiency:**
- Estimated vs actual time (track in each phase artifact)
- Number of human interventions required (fewer = better autonomous execution)
- Rework cycles (minimal preferred)

**Stability:**
- MVP regression rate = 0% (nothing broken)
- System uptime during testing = 100%
- Performance degradation <10% vs baseline

---

## ARTIFACTS SUMMARY (Todos los entregables)

| # | Artifact Name | Cuándo | Contenido |
|---|---------------|--------|-----------|
| 1 | `01-context-analysis.md` | Step 1 | Análisis MVP + Guide + Gaps |
| 2 | `02-implementation-plan.md` | Step 2 | Roadmap detallado por fases |
| 3 | `03-phase-X-completion.md` | Step 3 (por fase) | Evidencia de cada fase |
| 4 | `04-test-results-full.json` | Step 4 | Results + coverage |
| 5 | `05-documentation-package/` | Step 5 | Docs técnicas y usuario |
| 6 | `06-final-validation-report.md` | Step 6 | Checklist final + sign-off |

---

## POST-WORKFLOW ACTIONS (Después de completar)

1. **Git Commit Estratégico**
```bash
git add .
git commit -m "feat: Complete BlueMetrics platform build from MVP

- Implemented all features from GUIA_COMPLETA_BLUEMETRICS.md
- Enhanced EPANET integration (epanet/)
- Added advanced Grafana dashboards (grafana/)
- Built API backend (scripts/api/)
- Created data processing pipelines (scripts/processing/)
- Full test suite with >80% coverage
- Comprehensive documentation (docs/)

Build workflow artifacts available in .agents/output/"
```

2. **Crear Release Tag** (opcional)
```bash
git tag -a v2.0.0 -m "BlueMetrics Complete Platform"
git push origin v2.0.0
```

3. **Notificar al Usuario**
```
✅ WORKFLOW COMPLETED SUCCESSFULLY

Resumen:
- Fases completadas: X/Y
- Archivos modificados: N
- Archivos nuevos: M
- Tests: P passing, Q failing
- Coverage: R%

Próximos pasos sugeridos:
- Review artifacts en .agents/output/
- Testing manual en ambiente staging
- Deploy a producción
```

---

**Workflow Version:** 1.0  
**Compatible With:** Google Antigravity Agent System  
**Project:** Gemelo Hidráulico → BlueMetrics Platform  
**Last Updated:** 2026-07-07
```

---