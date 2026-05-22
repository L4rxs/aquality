# 🔐 Workflow: Fase 7.5a - Seguridad & RBAC Unificado
## Trigger
`/run-7.5a`
## Contexto
Ejecuta DESPUÉS del análisis inicial. Se asume que `00-analisis-fase7.5.md` existe.
Este workflow cierra superficie de ataque, unifica autorización y elimina credenciales por defecto.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Endurecer CORS en `src/api/main.py`
* Reemplazar `allow_origins=["*"]` por lectura de `CORS_ORIGINS` desde `.env`.
* Separar perfiles `dev` (localhost) y `prod` (dominios reales).
* Añadir comentario `# 7.5-hardening: CORS por entorno`.

### 2. Proteger Routers Críticos
* Inyectar `Depends(get_current_user)` y `Depends(require_role("rol"))` en:
  `src/api/routers/red.py`, `alertas.py`, `municipios.py`, `simulaciones.py`.
* Mantener solo `/health` y `/api/v1/auth/login` como públicos.
* Validar que `FileResponse` en `reportes.py` verifique ruta dentro de `/app/reportes/` y `municipio_id` coincidente.

### 3. Limpiar Secretos y Defaults
* Rotar `SECRET_KEY` en comentarios de `.env.example`.
* Eliminar `admin123`, `CambiaEstaContrasena2025!` de `.env.example`, `docker-compose.yml` y `tests/conftest.py`.
* Asegurar que `.env` no esté versionado.

### 4. Validación
Ejecutar:
```bash
grep -r 'allow_origins=\["\*"\]' src/api/main.py && echo "FAIL: CORS permisivo" || echo "PASS: CORS controlado"
grep -c 'Depends(get_current_user)\|require_role' src/api/routers/{red,alertas,municipios,simulaciones}.py
# Debe mostrar >0 por archivo
grep -r 'admin123\|CambiaEstaContrasena' .env.example docker-compose.yml tests/conftest.py && echo "FAIL: Secretos expuestos" || echo "PASS: Secretos limpios"
```
## Output Esperado
* Archivos modificados: `src/api/main.py`, `src/api/routers/{red,alertas,municipios,simulaciones,reportes}.py`, `.env.example`, `docker-compose.yml`, `tests/conftest.py`
* CORS restringido por entorno, endpoints protegidos, sin credenciales default.
* Validación bash retorna PASS en los 3 checks.