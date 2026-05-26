# Rules: Fase 9 — Estabilización y Producción Portable

**Versión:** 1.0  
**Aplica a:** Fases 9.0 a 9.6  
**Última actualización:** 2026-05-23

---

## 🎯 Principio Fundamental

**NO AGREGAR FEATURES NUEVAS.** Esta fase es exclusivamente para:
- Estabilizar lo existente
- Validar reproducibilidad
- Documentar operación
- Empaquetar para producción

Cualquier feature nueva (WASM, PWA avanzada, BI, SCADA bidireccional) se pospone a Fase 10.

---

## 📐 Convenciones de Código

### Backend (Python)

1. **SQLAlchemy 2.x Core obligatorio**
   ```python
   # ✅ Correcto
   db.execute(text("SELECT * FROM tabla WHERE id = :id"), {"id": 1})
   
   # ❌ Incorrecto
   db.query(Tabla).filter(Tabla.id == 1).all()
   db.execute("SELECT * FROM tabla WHERE id = ?", (1,))
   ```

2. **Transacciones en Celery**
   ```python
   # ✅ Correcto
   with SessionLocal() as db:
       db.execute(text("..."))
       db.commit()
   
   # ❌ Incorrecto (causa transacciones anidadas)
   with SessionLocal() as db:
       with db.begin():  # NO
           db.execute(text("..."))
   ```

3. **Rutas de archivos temporales**
   ```python
   # ✅ Correcto (visible para todos los contenedores)
   CALIBRATION_TMP_DIR = os.getenv("CALIBRATION_TMP_DIR", "/app/tmp")
   
   # ❌ Incorrecto (invisible para workers)
   "/tmp" del contenedor app
   ```

4. **Cookies de sesión**
   ```python
   # ✅ Correcto
   secure = os.getenv("APP_ENV") == "production"
   response.set_cookie(key="access_token", value=token,
                       httponly=True, secure=secure, samesite="strict")
   
   # ❌ Incorrecto
   secure=False siempre  # Inseguro en producción
   ```

### Frontend (TypeScript/React)

1. **Tipado estricto obligatorio**
   ```typescript
   // ✅ Correcto
   interface KpiResponse { presion: number; ianc: number; }
   const fetchKpis = async (): Promise<KpiResponse> => { ... }
   
   // ❌ Incorrecto
   const fetchKpis = async (): Promise<any> => { ... }
   ```

2. **Lazy loading de rutas pesadas**
   ```typescript
   // ✅ Correcto
   const EscenariosView = lazy(() => import('./features/escenarios/EscenariosView'));
   
   // ❌ Incorrecto
   import EscenariosView from './features/escenarios/EscenariosView';
   ```

3. **Error Boundaries en cada Spoke**
   ```typescript
   <ErrorBoundary fallback={<SpokeErrorUI />}>
     <EscenariosView />
   </ErrorBoundary>
   ```

---

## 🧪 Testing Obligatorio

### Backend

1. **Cada cambio en backend debe pasar:**
   ```bash
   make test-backend
   # Esperado: 105 passed (mínimo)
   ```

2. **Smoke test después de cambios críticos:**
   ```bash
   make smoke
   # Esperado: ≥10/12 passed
   ```

3. **Tests nuevos requieren:**
   - Nombre descriptivo en español
   - Docstring explicando el caso
   - Fixture reutilizable si aplica
   - Zero regressions (no romper tests existentes)

### Frontend

1. **Cada cambio en frontend debe pasar:**
   ```bash
   cd frontend/bluemetrics-web && npm run lint && npm run build
   ```

2. **Lint warnings deben documentarse** en `docs/FRONTEND_LINT_WAIVER.md`

---

## 📦 Versionado

### Reglas de Versionado Semántico

- **MAJOR** (X.0.0): Cambios incompatibles en API o BD
- **MINOR** (0.X.0): Nuevas features compatibles hacia atrás
- **PATCH** (0.0.X): Correcciones de bugs

### Identidad de Release Única

**TODOS** estos componentes deben reportar la misma versión:

| Componente | Archivo | Variable/Campo |
|------------|---------|----------------|
| FastAPI | `src/api/main.py` | `app.version` |
| Health endpoint | `src/api/routers/health.py` | JSON response `version` |
| Frontend | `frontend/bluemetrics-web/package.json` | `version` |
| Docker tags | GHCR | `:v9.0.0` |
| CHANGELOG | `CHANGELOG.md` | Sección `## [9.0.0]` |
| README | `README.md` | Sección "Versión" |
| Estado proyecto | `ESTADO_ACTUAL_PROYECTO.md` | "Versión Actual" |

**Gate obligatorio:** Un solo comando debe poder extraer la versión de todos los componentes y validar que coinciden.

---

## 🔀 Conventional Commits

### Formato Obligatorio

```
<tipo>(<scope>): <descripción corta>

<descripción larga opcional>

<closes/issues opcional>
```

### Tipos Permitidos

| Tipo | Uso |
|------|-----|
| `feat` | Nueva feature (solo en Fases 10+) |
| `fix` | Corrección de bug |
| `docs` | Solo documentación |
| `style` | Formato, sin cambio de lógica |
| `refactor` | Refactorización sin cambio funcional |
| `test` | Agregar o corregir tests |
| `chore` | Mantenimiento, configs, deps |
| `ci` | Pipelines, CI/CD |
| `perf` | Mejoras de performance |

### Scopes para Fase 9

- `fase-9.0`: Estabilización
- `fase-9.1`: Empaquetado
- `fase-9.2`: CI/CD
- `fase-9.3`: Seguridad
- `fase-9.4`: Backup
- `fase-9.5`: Observabilidad
- `fase-9.6`: Handover
- `backend`, `frontend`, `docker`, `docs`, `scripts`

### Ejemplos Válidos

```bash
feat(fase-9.0): alinear versión única v9.0.0
fix(backend): corregir import verify_password en auth
chore(docker): crear Makefile con comandos estandarizados
docs(fase-9.0): agregar guía de testing reproducible
ci(fase-9.2): pipeline GitHub Actions para PRs
```

---

## 🔒 Seguridad Mínima

### Producción

1. **Cookies:** `secure=True` cuando `APP_ENV=production`
2. **CORS:** Orígenes explícitos desde variable de entorno
3. **Secrets:** Nunca hardcodeados, siempre desde `.env`
4. **Logs:** Sin información sensible (passwords, tokens, PII)
5. **Puertos:** Solo 80 y 443 expuestos al público
6. **SSH:** Solo vía Tailscale VPN

### Desarrollo

1. `.env` nunca commiteado
2. `.env.example` con valores placeholder
3. Validador de `.env` que verifique variables obligatorias

---

## 🐳 Docker

### Reglas de docker-compose.prod.yml

1. **NO bind mounts del repo** (`.:/app` prohibido)
2. **Imágenes versionadas desde GHCR**
3. **Límites de CPU/memoria** en cada servicio
4. **Restart policies:** `always` con `on-failure` fallback
5. **Healthchecks nativos** (Python, no curl)
6. **Variables desde `.env`** (no hardcodeadas)

### Reglas de Dockerfiles

1. **Multi-stage builds** para reducir tamaño
2. **Usuario no-root** (`appuser`)
3. **Sin `--reload`** en producción
4. **Layer caching optimizado** (requirements.txt antes de COPY)

---

## 📝 Documentación

### Archivos Obligatorios por Fase

| Fase | Archivos |
|------|----------|
| 9.0 | CHANGELOG.md, Makefile, scripts/, docs/TESTING.md |
| 9.1 | install.sh, uninstall.sh, doctor.sh, docker-compose.prod.yml |
| 9.2 | .github/workflows/, update.sh |
| 9.3 | Caddyfile, UFW rules, Tailscale config |
| 9.4 | backup.sh, restore.sh |
| 9.5 | docs/OBSERVABILIDAD.md |
| 9.6 | docs/RUNBOOK_OPERACION.md, docs/RUNBOOK_INCIDENTES.md |

### Formato de Documentación

1. **Markdown** con tablas, code blocks, diagramas
2. **Comandos reproducibles** (copy-paste debe funcionar)
3. **Screenshots solo si son necesarios** (preferir texto)
4. **Troubleshooting** en cada guía

---

## 🚫 Anti-Patrones Prohibidos en Fase 9

1. **Agregar features nuevas** (ir a Fase 10)
2. **Refactorizaciones masivas** (deuda técnica va a backlog)
3. **Cambios en schema de BD** sin migración versionada
4. **Endpoints sin tests**
5. **Scripts sin manejo de errores** (`set -e` obligatorio en bash)
6. **Variables hardcodeadas** (todo desde `.env` o args)
7. **Logs en stdout sin formato JSON** (en producción)
8. **Commits sin conventional commits**
9. **Tags automáticos en cada merge** (release manual)
10. **Exponer puertos internos al host** (solo 80/443 en prod)

---

## ✅ Gates Binarios

Cada sub-fase tiene gates **binarios**: pasa o no pasa. No hay "casi pasa".

### Ejemplo de Gate

```
Gate STEP 1: Las 3 salidas muestran `9.0.0`
  - Backend: 9.0.0 ✅
  - Frontend: 9.0.0 ✅
  - Health: 9.0.0 ✅
  → GATE SUPERADO
```

Si un gate no se supera después de 2 intentos:
1. Documentar el error
2. Capturar evidencia (logs, outputs)
3. Reportar al usuario
4. Esperar instrucciones

---

## 📊 Métricas de Éxito

### Fase 9.0 (Estabilización)
- 105 tests backend passing
- 12/12 smoke tests passing
- 0 errores lint frontend
- 3 componentes alineados en versión

### Fase 9.1 (Empaquetado)
- Instalación en Ubuntu virgen < 15 min
- `doctor.sh` verde en instalación limpia

### Fase 9.2 (CI/CD)
- CI pipeline < 10 min
- Release candidate instalable desde GHCR
- Rollback probado al menos 1 vez

### Fase 9.3 (Seguridad)
- HTTPS con candado verde
- SSH solo por Tailscale
- 0 CVEs críticos en imágenes

### Fase 9.4 (Backup)
- Backup diario automático
- Restore completo < 30 min
- Retención 7/4/6 funcionando

### Fase 9.5 (Observabilidad)
- Incidente simulado detectado < 2 min
- Alerta llega a Telegram/email

### Fase 9.6 (Handover)
- Persona externa ejecuta: salud, CSV, alerta, backup, restore, update
- Runbooks firmados por cliente

---

## 🎓 Mentalidad del Agente

1. **Pragmatismo sobre perfección:** Un sistema que funciona es mejor que uno perfecto que no existe.
2. **Evidencia sobre declaración:** Los documentos dicen "completo", los comandos dicen la verdad.
3. **Reproducibilidad es reina:** Si no puedes reproducirlo en servidor virgen, no está listo.
4. **Deuda técnica controlada:** Se documenta, no se ignora.
5. **Cliente real, no demo:** El ingeniero municipal con laptop de 1366x768 es el usuario final.