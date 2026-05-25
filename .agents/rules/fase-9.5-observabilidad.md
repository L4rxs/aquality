# Rules: Fase 9.5 — Observabilidad Pragmática

**Versión:** 1.0  
**Aplica a:** Fase 9.5 exclusivamente  
**Última actualización:** 2026-05-23  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales)

---

## 🎯 Principio Fundamental

**OBSERVABILIDAD = SALUD + FRESCURA + TENDENCIA.** No basta con saber si el sistema "está vivo". Hay que saber si los datos son frescos, si el rendimiento se está degradando, y si las tendencias indican problemas futuros.

Las tres dimensiones son obligatorias:
1. **Salud:** ¿Están todos los componentes funcionando? (postgres, redis, celery, api)
2. **Frescura:** ¿Los datos críticos son recientes? (última simulación, última telemetría)
3. **Tendencia:** ¿El sistema se está degradando? (latencia creciente, colas creciendo)

---

## 🩺 Health Endpoint

### Reglas Obligatorias para `/health`

1. **Estructura de respuesta enriquecida**
   ```json
   {
     "status": "healthy|degraded|unhealthy",
     "version": "9.5.0",
     "timestamp": "2026-05-23T14:32:00Z",
     "dependencies": {
       "postgres": {"status": "healthy", "municipios_activos": 4},
       "redis": {"status": "healthy", "used_memory_mb": 45.2},
       "celery": {"status": "healthy", "workers": [...], "count": 3}
     },
     "data_freshness": {
       "ultima_simulacion": {
         "timestamp": "2026-05-23T14:00:00Z",
         "age_minutes": 32.5,
         "status": "fresh"
       }
     }
   }
   ```

2. **Códigos HTTP semánticos**
   ```python
   # ✅ Correcto
   if status == "healthy": return 200
   elif status == "degraded": return 200  # Sigue funcionando
   else: return 503  # Service Unavailable
   
   # ❌ Prohibido
   return 200  # Siempre, sin importar estado
   ```

3. **Rate limiting obligatorio**
   ```python
   # ✅ Correcto — 60 requests/min por IP
   health_limiter = RateLimiter(max_requests=60, window_seconds=60)
   
   # ❌ Prohibido — sin rate limit
   @app.get("/health")
   def health(): ...
   ```

4. **Timeouts en todas las verificaciones**
   ```python
   # ✅ Correcto — timeout de 2 segundos
   r = redis.from_url(redis_url, socket_timeout=2)
   inspect = celery_app.control.inspect(timeout=2.0)
   
   # ❌ Prohibido — timeouts por defecto (pueden ser 30s+)
   r = redis.from_url(redis_url)
   ```

5. **Manejo de errores sin crash**
   ```python
   # ✅ Correcto — captura y reporta
   try:
       db.execute(text("SELECT 1"))
       return {"status": "healthy"}
   except Exception as e:
       return {"status": "unhealthy", "error": str(e)}
   
   # ❌ Prohibido — propagar excepción
   db.execute(text("SELECT 1"))  # Si falla, /health falla
   ```

6. **Frescura de datos críticos**
   ```python
   # ✅ Correcto — verifica última simulación
   last_sim = db.execute(text(
       "SELECT MAX(timestamp) FROM resultados_simulacion"
   )).scalar()
   age_minutes = (now - last_sim).total_seconds() / 60
   status = "fresh" if age_minutes < 90 else "stale"
   
   # ❌ Prohibido — solo verifica conexión
   db.execute(text("SELECT 1"))  # No dice nada de datos
   ```

---

## 📝 Logs Estructurados

### Reglas para `structlog`

1. **JSON en producción, texto en desarrollo**
   ```python
   # ✅ Correcto
   if is_production:
       renderer = structlog.processors.JSONRenderer()
   else:
       renderer = structlog.dev.ConsoleRenderer(colors=True)
   
   # ❌ Prohibido — siempre texto
   renderer = structlog.dev.ConsoleRenderer()
   ```

2. **Campos obligatorios en cada log**
   ```python
   # ✅ Correcto — contexto completo
   logger.info(
       "request_completed",
       method="GET",
       path="/api/v1/calibracion/historial",
       status_code=200,
       duration_ms=145.2,
       user_id=42,
       client_ip="192.168.1.100"
   )
   
   # ❌ Prohibido — sin contexto
   logger.info("request completed")
   ```

3. **Niveles de log apropiados**
   ```python
   # ✅ Correcto
   logger.debug("db_query", query=query, params=params)  # Solo dev
   logger.info("login_exitoso", user_id=user.id)          # Eventos normales
   logger.warning("rate_limit_cercano", remaining=5)      # Atención
   logger.error("db_connection_failed", error=str(e))     # Fallos
   logger.critical("data_loss", records_lost=1000)        # Crítico
   
   # ❌ Prohibido
   logger.info("error occurred")  # Error como info
   ```

4. **Nunca loggear información sensible**
   ```python
   # ✅ Correcto
   logger.info("login_attempt", username=username)  # Sin password
   
   # ❌ Prohibido
   logger.info("login", user=username, password=password)
   logger.info("jwt_token", token=token)
   logger.info("db_query_with_secrets", query=query_with_passwords)
   ```

5. **Middleware de request logging**
   ```python
   # ✅ Correcto — loggear cada request
   async def log_requests(request, call_next):
       start = time.time()
       response = await call_next(request)
       duration_ms = (time.time() - start) * 1000
       logger.info("request_completed",
                   method=request.method,
                   path=request.url.path,
                   status_code=response.status_code,
                   duration_ms=round(duration_ms, 2))
       return response
   
   app.middleware("http")(log_requests)
   ```

6. **Timestamps ISO 8601**
   ```python
   # ✅ Correcto
   structlog.processors.TimeStamper(fmt="iso")
   # Output: "2026-05-23T14:32:00.123456Z"
   
   # ❌ Prohibido — timestamps custom
   structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S")
   ```

---

## 📡 Uptime Kuma

### Reglas para Configuración

1. **Servicio independiente del stack principal**
   ```yaml
   # ✅ Correcto — contenedor separado
   uptime-kuma:
     image: louislam/uptime-kuma:1.23.13
     container_name: bm_uptime_kuma
     restart: always
     volumes:
       - uptime_kuma_data:/app/data
     ports:
       - "127.0.0.1:3001:3001"
   
   # ❌ Prohibido — mezclado con servicios críticos
   ```

2. **Monitores obligatorios**
   ```
   ✅ API HTTPS (cada 60s)
   ✅ Health endpoint (cada 30s)
   ✅ Grafana (cada 60s)
   ✅ PostgreSQL docker health (cada 60s)
   ✅ Redis docker health (cada 60s)
   ```

3. **BasicAuth obligatorio**
   ```caddyfile
   # ✅ Correcto — protegido
   kuma.{$DOMAIN} {
       basicauth {
           {$KUMA_ADMIN_USER} {$KUMA_ADMIN_HASH}
       }
       reverse_proxy localhost:3001
   }
   
   # ❌ Prohibido — público
   kuma.{$DOMAIN} {
       reverse_proxy localhost:3001
   }
   ```

4. **Intervalos de monitoreo apropiados**
   ```
   /health → cada 30s (crítico)
   API HTTPS → cada 60s (importante)
   Grafana → cada 60s (operativo)
   Docker health → cada 60s (infraestructura)
   ```

5. **Retries y timeouts**
   ```
   timeout: 10s
   retries: 2
   retry_interval: 60s
   accepted_statuscodes: 200-299
   ```

---

## 🔔 Sistema de Alertas

### Reglas para Alertas

1. **Toda alerta debe tener estos campos**
   ```python
   # ✅ Correcto
   alert_sender.send_alert(
       severity=AlertSeverity.CRITICAL,
       title="PostgreSQL caído",
       message="El componente postgres reporta estado unhealthy.",
       context={
           "component": "postgres",
           "error": "connection refused",
           "system_status": "unhealthy"
       },
       action_suggested="Reiniciar postgres: docker compose restart postgres"
   )
   
   # ❌ Prohibido — alerta sin contexto
   alert_sender.send_alert("algo falló")
   ```

2. **Tres niveles de severidad**
   ```python
   class AlertSeverity(str, Enum):
       CRITICAL = "critical"  # Servicio caído, datos perdidos
       WARNING = "warning"    # Degradación, atención necesaria
       INFO = "info"          # Informativo (usar con moderación)
   ```

3. **Alertas accionables, no ruido**
   ```python
   # ✅ Correcto — acción específica
   action_suggested="Reiniciar postgres: docker compose restart postgres"
   
   # ❌ Prohibido — acción vaga
   action_suggested="revisar el sistema"
   ```

4. **Umbral de alerta bien definido**
   ```python
   # ✅ Correcto — umbrales claros
   if age_minutes > 180:
       severity = CRITICAL
   elif age_minutes > 90:
       severity = WARNING
   else:
       no_alert
   
   # ❌ Prohibido — alertar por todo
   if age_minutes > 0:
       send_alert()
   ```

5. **Deduplicación de alertas**
   ```python
   # ✅ Correcto — no enviar misma alerta cada 5 min
   # Implementar cooldown por tipo de alerta (ej: 1 hora)
   
   # ❌ Prohibido — spam de alertas
   # Cada 5 min envía "postgres caído" aunque ya se haya enviado
   ```

6. **Múltiples canales de entrega**
   ```python
   # ✅ Correcto — Telegram + email
   if telegram_configured: send_telegram(alert)
   if email_configured: send_email(alert)
   
   # ❌ Prohibido — solo un canal
   send_telegram(alert)  # Si Telegram falla, no hay alerta
   ```

---

## 📊 Grafana Dashboards

### Reglas para Dashboards

1. **Datasource auto-provisionado**
   ```yaml
   # ✅ Correcto — provisioning
   apiVersion: 1
   datasources:
     - name: BlueMetrics PostgreSQL
       type: postgres
       url: postgres:5432
       database: bluemetrics
       isDefault: true
   
   # ❌ Prohibido — configuración manual
   # Click en UI, ingresar credenciales
   ```

2. **Paneles obligatorios en "System Health"**
   ```
   ✅ Municipios activos (stat)
   ✅ Última simulación (stat con tiempo transcurrido)
   ✅ Alertas por severidad últimas 24h (pie chart)
   ✅ Alertas recientes (table)
   ```

3. **Queries optimizadas**
   ```sql
   -- ✅ Correcto — con límites y filtros
   SELECT creada_en, tipo, severidad
   FROM alertas
   WHERE creada_en > NOW() - INTERVAL '24 hours'
   ORDER BY creada_en DESC
   LIMIT 20
   
   -- ❌ Prohibido — sin límites
   SELECT * FROM alertas
   ```

4. **Refresh interval apropiado**
   ```
   System Health dashboard → 30s
   Historical reports → 5min
   Real-time telemetry → 10s
   ```

5. **Variables de dashboard para filtros**
   ```
   $municipio (dropdown de municipios)
   $time_range (selector de tiempo)
   $severity (dropdown de severidades)
   ```

---

## 🔥 Incident Drill

### Reglas para Simulación de Incidentes

1. **Drill obligatorio antes de cerrar fase**
   ```bash
   # ✅ Correcto — ejecutar drill
   ./scripts/drill-incident.sh
   # Documentar tiempo de detección
   
   # ❌ Prohibido — cerrar fase sin drill
   ```

2. **Métrica clave: tiempo de detección**
   ```
   Objetivo: < 10 minutos desde el fallo hasta la alerta
   Aceptable: < 15 minutos
   Inaceptable: > 15 minutos
   ```

3. **Drill documentado con evidencia**
   ```markdown
   ## Incident Drill Report
   
   | Métrica | Valor |
   |---------|-------|
   | Inicio del fallo | 14:32:00 |
   | Detección automática | 14:37:15 |
   | Tiempo total | 315 segundos |
   | Alerta recibida | Telegram ✅ Email ✅ |
   | Sistema restaurado | ✅ |
   ```

4. **Servicio restaurado después del drill**
   ```bash
   # ✅ Correcto — restaurar
   docker compose start celery-sim
   # Verificar que todo está healthy
   
   # ❌ Prohibido — dejar servicio caído
   ```

5. **Drill ejecutado en horario de baja demanda**
   ```
   Horarios recomendados:
   - Madrugada (2-5 AM)
   - Fin de semana
   - Horario de almuerzo
   
   Evitar:
   - Horario pico de operación (7-10 AM, 6-9 PM)
   - Días de reportes regulatorios (1 de cada mes)
   ```

---

## 🚫 Anti-Patrones Prohibidos en Fase 9.5

1. **Health endpoint sin frescura de datos**
   - Solo verificar "está vivo" es insuficiente
   - Debe reportar edad de datos críticos

2. **Logs sin estructura**
   - Texto plano no parseable en producción
   - JSON obligatorio para tooling de observabilidad

3. **Alertas sin contexto**
   - "Algo falló" no es accionable
   - Toda alerta debe tener severidad, contexto y acción sugerida

4. **Alertas excesivas (fatiga)**
   - Alertar por todo causa que se ignoren
   - Solo alertar cuando acción humana es necesaria

5. **Uptime Kuma dentro del mismo stack**
   - Si el stack cae, el monitor también
   - Idealmente en servidor separado, mínimo en contenedor independiente

6. **Dashboards sin datos reales**
   - Paneles con queries vacías son inútiles
   - Todo dashboard debe mostrar métricas accionables

7. **Rate limiting ausente en endpoints públicos**
   - `/health` sin rate limit es vulnerable a DoS
   - Siempre proteger con rate limiter

8. **Logs con información sensible**
   - Passwords, tokens, PII nunca en logs
   - Usar masking o exclusión

9. **Drill de incidente omitido**
   - Sin drill no se valida el sistema de alertas
   - Obligatorio antes de cerrar fase

10. **Monitores sin alertas configuradas**
    - Uptime Kuma sin notificaciones es solo un dashboard
    - Configurar al menos un canal (Telegram o email)

---

## 📊 Métricas de Éxito de Fase 9.5

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Tiempo de detección de incidente | < 10 min | Drill documentado |
| Cobertura de monitores | 5+ servicios | Uptime Kuma |
| Tasa de alertas falsas | < 5% | Revisión semanal |
| Logs estructurados | 100% JSON en prod | `docker logs` |
| Dashboards con datos | 100% paneles activos | Grafana |
| Rate limiting en /health | 60 req/min | Test con curl |
| Tiempo de respuesta de /health | < 500ms | Benchmark |

---

## 🎓 Mentalidad del Agente en Fase 9.5

1. **Observabilidad es salud + frescura + tendencia:** No basta con "está vivo"
2. **Alertas accionables, no ruido:** Cada alerta debe decir qué hacer
3. **Monitoreo externo es crítico:** Uptime Kuma detecta lo que health interno no ve
4. **Logs estructurados son obligatorios:** JSON en producción, siempre
5. **Rate limiting protege el sistema:** Todo endpoint público lo necesita
6. **Drill valida el sistema:** Sin drill, no hay confianza en las alertas
7. **Dashboards deben ser accionables:** Mostrar métricas que llevan a decisiones
8. **Deduplicación evita fatiga:** No spamear con la misma alerta
9. **Contexto completo en cada log:** Método, path, status, duración, usuario
10. **Timeouts en todo:** Ninguna verificación debe bloquear más de 2-3 segundos

---

## 📚 Referencias

### Guías del Proyecto
- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.3-seguridad.md` — Seguridad productiva
- `.agents/workflows/15-fase9.5-observabilidad.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección de producción

### Recursos Externos
- [structlog Documentation](https://www.structlog.org/)
- [Uptime Kuma Documentation](https://github.com/louislam/uptime-kuma)
- [Grafana Provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [SRE Book - Monitoring](https://sre.google/sre-book/monitoring-distributed-systems/)
- [Three Pillars of Observability](https://www.oreilly.com/library/view/distributed-systems-observability/9781492033431/)