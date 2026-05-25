# Rules: Fase 9.3 — Seguridad Productiva

**Versión:** 1.0  
**Aplica a:** Fase 9.3 exclusivamente  
**Última actualización:** 2026-05-23  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales)

---

## 🎯 Principio Fundamental

**DEFENSA EN PROFUNDIDAD (3 CAPAS).** La seguridad no es una sola barrera, son tres capas independientes que se refuerzan mutuamente:

1. **Capa 1 — UFW Firewall:** Solo puertos 80/443 públicos, SSH solo vía Tailscale
2. **Capa 2 — Caddy Proxy Reverso:** HTTPS automático, BasicAuth para servicios internos
3. **Capa 3 — Tailscale VPN:** Red privada virtual para acceso administrativo

Si una capa falla, las otras dos siguen protegiendo el sistema.

---

## 🔒 Arquitectura de Seguridad

```
INTERNET PÚBLICO
    │
    ▼ Solo 80/443
┌──────────────────────────────────┐
│  CAPA 1: UFW FIREWALL            │
│  • Default: DENY ALL INCOMING   │
│  • Allow: 80, 443 (Caddy)       │
│  • Allow: 22 solo en tailscale0 │
└──────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────┐
│  CAPA 2: CADDY PROXY REVERSO     │
│  • HTTPS automático              │
│  • BasicAuth para Grafana/Kuma   │
│  • Redirección HTTP → HTTPS      │
└──────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────┐
│  CAPA 3: TAILSCALE VPN           │
│  • Red privada 100.x.x.x        │
│  • SSH solo vía VPN              │
│  • NAT traversal automático      │
└──────────────────────────────────┘
```

---

## 🌐 Caddy Proxy Reverso

### Reglas Obligatorias para `Caddyfile`

1. **Parametrización con `${DOMAIN}`**
   ```caddyfile
   # ✅ Correcto — parametrizado
   {$DOMAIN} {
       reverse_proxy localhost:8000
   }
   
   # ❌ Prohibido — dominio hardcodeado
   bluemetrics.empresa.com {
       reverse_proxy localhost:8000
   }
   ```

2. **HTTPS automático (Let's Encrypt por defecto)**
   ```caddyfile
   # Producción: Let's Encrypt automático
   {$DOMAIN} {
       reverse_proxy localhost:8000
   }
   
   # Desarrollo local: descomentar local_certs
   {
       # local_certs  # Descomentar para dev
   }
   ```

3. **BasicAuth para servicios internos**
   ```caddyfile
   grafana.{$DOMAIN} {
       basicauth {
           {$GRAFANA_ADMIN_USER} {$GRAFANA_ADMIN_HASH}
       }
       reverse_proxy localhost:3000
   }
   ```

4. **Hashes bcrypt generados con Caddy**
   ```bash
   # ✅ Correcto — hash bcrypt
   caddy hash-password --plaintext "MiPasswordSeguro"
   # Output: $2a$14$...
   
   # ❌ Prohibido — password en texto plano
   basicauth {
       admin MiPasswordSeguro
   }
   ```

5. **Redirección HTTP → HTTPS obligatoria**
   ```caddyfile
   :80 {
       redir https://{host}{uri} permanent
   }
   ```

6. **Headers de forwarded correctos**
   ```caddyfile
   reverse_proxy localhost:8000 {
       header_up X-Real-IP {remote_host}
       header_up X-Forwarded-For {remote_host}
       header_up X-Forwarded-Proto {scheme}
   }
   ```

7. **Logs JSON estructurados**
   ```caddyfile
   log {
       output file /var/log/caddy/api-access.log
       format json
   }
   ```

### Reglas para `.env.caddy`

1. **Hashes bcrypt, nunca passwords en texto plano**
   ```bash
   # ✅ Correcto
   GRAFANA_ADMIN_HASH=$2a$14$ZkQ1...
   
   # ❌ Prohibido
   GRAFANA_ADMIN_PASSWORD=MiPassword123
   ```

2. **Permisos restrictivos (640)**
   ```bash
   chmod 640 /etc/caddy/.env
   chown root:caddy /etc/caddy/.env
   ```

3. **Dominio parametrizado**
   ```bash
   # Desarrollo
   DOMAIN=localhost
   
   # Producción
   DOMAIN=bluemetrics.empresa.com
   ```

### Caddy como Paquete del Sistema (NO Docker)

```bash
# ✅ Correcto — paquete del sistema
sudo apt install caddy
sudo systemctl enable caddy

# ❌ Prohibido — contenedor Docker
docker run caddy/caddy
```

**Razón:** Caddy es el único punto expuesto al internet. Debe correr como servicio del sistema con capacidades limitadas, no dentro de Docker.

---

## 🔥 UFW (Uncomplicated Firewall)

### Reglas Obligatorias

1. **Política default deny**
   ```bash
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   ```

2. **Solo 3 puertos públicos**
   ```bash
   # ✅ Correcto — mínimo indispensable
   sudo ufw allow 80/tcp   comment "HTTP → Caddy redirige a HTTPS"
   sudo ufw allow 443/tcp  comment "HTTPS producción (Caddy)"
   sudo ufw allow 22/tcp   comment "SSH temporal (mover a Tailscale)"
   
   # ❌ Prohibido — puertos innecesarios
   sudo ufw allow 5432/tcp  # PostgreSQL expuesto
   sudo ufw allow 6379/tcp  # Redis expuesto
   sudo ufw allow 3000/tcp  # Grafana expuesto
   ```

3. **SSH solo en interfaz Tailscale (después de configurar VPN)**
   ```bash
   # Paso 1: Permitir SSH temporalmente en todas las interfaces
   sudo ufw allow 22/tcp
   
   # Paso 2: Instalar y configurar Tailscale
   sudo tailscale up
   
   # Paso 3: Mover SSH solo a Tailscale
   sudo ufw delete allow 22/tcp
   sudo ufw allow in on tailscale0 to any port 22
   ```

4. **Confirmación antes de activar**
   ```bash
   # ⚠️ ADVERTENCIA: Verificar SSH permitido antes de activar
   sudo ufw status | grep "22/tcp"
   # Debe mostrar: 22/tcp ALLOW Anywhere
   
   # Solo entonces activar
   sudo ufw enable
   ```

5. **Script con advertencia crítica**
   ```bash
   echo "⚠️  ADVERTENCIA: Si estás por SSH y activas UFW sin permitir"
   echo "    el puerto 22, PERDERÁS ACCESO al servidor."
   read -p "¿Continuar? (escribe 'SI'): " CONFIRM
   [ "$CONFIRM" != "SI" ] && exit 0
   ```

### Anti-Patrón Crítico

```bash
# ❌ NUNCA hacer esto
sudo ufw enable  # Sin verificar que SSH está permitido
# Resultado: Te bloqueas del servidor permanentemente
```

---

## 🔐 Tailscale VPN

### Reglas Obligatorias

1. **Instalación desde script oficial**
   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   ```

2. **Autorización interactiva**
   ```bash
   sudo tailscale up
   # Abre URL en navegador para autorizar en dashboard
   ```

3. **SSH solo vía Tailscale**
   ```bash
   # Después de instalar Tailscale y autorizar:
   sudo ufw delete allow 22/tcp
   sudo ufw allow in on tailscale0 to any port 22
   ```

4. **Obtención de IP de Tailscale**
   ```bash
   TAILSCALE_IP=$(tailscale ip -4)
   echo "IP de Tailscale: $TAILSCALE_IP"
   echo "SSH: ssh bmadmin@$TAILSCALE_IP"
   ```

5. **Script idempotente**
   ```bash
   # Verificar si ya está instalado
   if command -v tailscale &>/dev/null; then
       echo "Tailscale ya instalado: $(tailscale version)"
   else
       curl -fsSL https://tailscale.com/install.sh | sh
   fi
   
   # Verificar si ya está conectado
   if tailscale status &>/dev/null; then
       echo "Tailscale ya conectado"
   else
       tailscale up
   fi
   ```

### Ventajas de Tailscale sobre WireGuard Self-Hosted

- ✅ **NAT traversal automático:** Funciona detrás de CGNAT
- ✅ **Coordinación automática:** Servidores DERP manejan conexión
- ✅ **Sin IP pública fija:** No requiere configurar DNS dinámico
- ✅ **ACLs declarativas:** Control de acceso granular
- ✅ **Cliente multiplataforma:** Windows, Mac, Linux, iOS, Android

---

## 🍪 Cookies Seguras y CORS

### Reglas para Cookies de Sesión

1. **`secure=True` en producción**
   ```python
   # ✅ Correcto
   secure = os.getenv("APP_ENV") == "production"
   response.set_cookie(
       key="access_token",
       value=token,
       httponly=True,
       secure=secure,  # True en producción (HTTPS)
       samesite="strict" if settings.APP_ENV == "production" else "lax",
       max_age=settings.JWT_EXPIRY_HOURS * 3600
   )
   
   # ❌ Prohibido
   response.set_cookie(
       key="access_token",
       value=token,
       httponly=True,
       secure=False,  # Inseguro en HTTPS
       samesite="lax"
   )
   ```

2. **HttpOnly obligatorio**
   ```python
   # ✅ Correcto — JavaScript no puede leer la cookie
   httponly=True
   
   # ❌ Prohibido — vulnerable a XSS
   httponly=False
   ```

3. **SameSite strict en producción**
   ```python
   # Producción: strict (previene CSRF)
   samesite="strict"
   
   # Desarrollo: lax (permite some cross-site)
   samesite="lax"
   ```

### Reglas para CORS

1. **Orígenes explícitos desde variable de entorno**
   ```python
   # ✅ Correcto
   CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
   app.add_middleware(
       CORSMiddleware,
       allow_origins=CORS_ORIGINS,
       allow_credentials=True,
       allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
       allow_headers=["Authorization", "Content-Type"],
   )
   
   # ❌ Prohibido
   app.add_middleware(
       CORSMiddleware,
       allow_origins=["*"],  # Demasiado permisivo
       allow_credentials=True,
       allow_methods=["*"],
       allow_headers=["*"],
   )
   ```

2. **`.env.example` incluye CORS_ORIGINS**
   ```bash
   # Desarrollo
   CORS_ORIGINS=http://localhost:5173
   
   # Producción
   CORS_ORIGINS=https://bluemetrics.empresa.com
   ```

---

## 🔄 Rotación de Credenciales

### Reglas para `rotate-secrets.sh`

1. **Confirmación explícita**
   ```bash
   read -p "¿Rotar credenciales? (escribe 'ROTAR'): " CONFIRM
   [ "$CONFIRM" != "ROTAR" ] && exit 0
   ```

2. **Backup antes de rotar**
   ```bash
   TIMESTAMP=$(date +%Y%m%d_%H%M%S)
   cp /opt/bluemetrics/.env /var/backups/bluemetrics/.env.backup.$TIMESTAMP
   chmod 600 /var/backups/bluemetrics/.env.backup.$TIMESTAMP
   ```

3. **Generación con openssl rand**
   ```bash
   NEW_SECRET_KEY=$(openssl rand -hex 32)
   NEW_POSTGRES_PASSWORD=$(openssl rand -base64 32)
   NEW_GRAFANA_PASSWORD=$(openssl rand -base64 24)
   ```

4. **Actualizar .env y DATABASE_URL**
   ```bash
   sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$NEW_SECRET_KEY|" .env
   sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$NEW_POSTGRES_PASSWORD|" .env
   sed -i "s|postgresql://[^:]*:[^@]*@|postgresql://bluemetrics_user:$NEW_POSTGRES_PASSWORD@|" .env
   ```

5. **Reiniciar servicios**
   ```bash
   docker compose -f docker-compose.prod.yml down
   docker compose -f docker-compose.prod.yml up -d
   ```

6. **Mostrar nuevas credenciales UNA SOLA VEZ**
   ```bash
   echo "🔐 NUEVAS CREDENCIALES (GUARDAR EN LUGAR SEGURO):"
   echo "  SECRET_KEY: $NEW_SECRET_KEY"
   echo "  POSTGRES_PASSWORD: $NEW_POSTGRES_PASSWORD"
   echo "  GRAFANA_ADMIN_PASSWORD: $NEW_GRAFANA_PASSWORD"
   ```

### Política de Rotación Recomendada

| Secreto | Frecuencia | Justificación |
|---------|-----------|---------------|
| `SECRET_KEY` | Cada 90 días | Invalida todos los JWTs activos |
| `POSTGRES_PASSWORD` | Cada 180 días | Buenas prácticas de seguridad |
| `GRAFANA_ADMIN_PASSWORD` | Cada 90 días | Acceso a dashboards sensibles |
| Hashes BasicAuth | Cada 90 días | Acceso a servicios internos |

---

## 🛡️ Seguridad de Aplicación

### Reglas para `auth.py`

1. **Verificación de password actual antes de cambiar**
   ```python
   @router.post("/cambiar-password")
   async def cambiar_password(
       request: PasswordChangeRequest,
       current_user: dict = Depends(get_current_user),
       db: Session = Depends(get_db)
   ):
       # Verificar password actual
       if not verify_password(request.current_password, current_user["hashed_password"]):
           raise HTTPException(status_code=400, detail="Password actual incorrecto")
       
       # Hash nuevo password
       new_hash = hash_password(request.new_password)
       
       # Actualizar en BD
       db.execute(text("""
           UPDATE usuarios SET hashed_password = :hash
           WHERE id = :user_id
       """), {"hash": new_hash, "user_id": current_user["id"]})
       db.commit()
   ```

2. **Import correcto de `verify_password`**
   ```python
   # ✅ Correcto
   from src.api.core.security import verify_password, hash_password
   
   # ❌ Prohibido (causa NameError)
   # Falta importar verify_password
   ```

### Reglas para Logs

1. **NUNCA loggear información sensible**
   ```python
   # ✅ Correcto
   logger.info("login_exitoso", user_id=user.id, ip=request.client.host)
   
   # ❌ Prohibido
   logger.info(f"Login: user={username}, password={password}")
   ```

2. **Logs JSON estructurados en producción**
   ```python
   import structlog
   
   logger = structlog.get_logger()
   logger.info("simulacion_completada",
               nodo_id="J-123",
               presion=25.4,
               timestamp="2026-05-23T14:32:00Z")
   ```

---

## 🚫 Anti-Patrones Prohibidos en Fase 9.3

1. **Caddy en Docker**
   - Caddy debe correr como paquete del sistema, no en contenedor
   - Es el único punto expuesto al internet

2. **Password en texto plano en Caddyfile**
   - Siempre usar hashes bcrypt generados con `caddy hash-password`

3. **UFW sin verificar SSH**
   - Activar UFW sin permitir SSH = bloqueo permanente del servidor

4. **Puertos de BD/Redis expuestos**
   - PostgreSQL (5432), Redis (6379) NUNCA deben estar públicos
   - Solo accesibles desde red interna Docker

5. **`secure=False` en producción**
   - Cookies sin `secure=True` en HTTPS son vulnerables a MITM

6. **CORS con `allow_origins=["*"]`**
   - Demasiado permisivo, vulnerable a CSRF
   - Siempre especificar orígenes explícitos

7. **SSH público después de instalar Tailscale**
   - Debe cerrarse el puerto 22 público y dejar solo Tailscale

8. **Sin rotación de credenciales**
   - Secrets deben rotarse periódicamente (90-180 días)

9. **Logs con información sensible**
   - Passwords, tokens, PII nunca deben aparecer en logs

10. **BasicAuth sin UFW + Tailscale**
    - BasicAuth solo es seguro si el puerto está cerrado al público
    - UFW + Tailscale proveen la primera capa de defensa

---

## 📊 Métricas de Éxito de Fase 9.3

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Puertos públicos | Solo 80/443 | `sudo ufw status` |
| SSH vía Tailscale | 100% | `ssh bmadmin@100.x.x.x` funciona |
| HTTPS válido | Candado verde | `curl -I https://domain` |
| BasicAuth activo | En Grafana/Kuma/MLflow | Login requerido |
| Cookies seguras | `secure=True` en prod | Inspección de cookies |
| CORS estricto | Orígenes explícitos | Response headers |
| CVEs críticos | 0 | `trivy image` sin críticos |
| Credenciales rotadas | Cada 90-180 días | Fecha de última rotación |

---

## 🎓 Mentalidad del Agente en Fase 9.3

1. **Defensa en profundidad:** 3 capas independientes, si una falla las otras protegen
2. **HTTPS obligatorio:** Todo el tráfico público cifrado, sin excepciones
3. **Zero trust networking:** SSH solo vía VPN, nada de puertos abiertos innecesarios
4. **BasicAuth es suficiente:** Para servicios internos protegidos por UFW + Tailscale
5. **Caddy parametrizado:** Mismo Caddyfile funciona en dev (CA interna) y prod (Let's Encrypt)
6. **UFW antes que Tailscale:** Configurar firewall ANTES de cerrar SSH público
7. **Tailscale antes que cerrar SSH:** Instalar VPN ANTES de eliminar regla de SSH público
8. **Rotación periódica:** Secrets no son eternos, deben rotarse cada 90-180 días
9. **Logs sin secretos:** Información sensible NUNCA en logs
10. **El cliente no debe ver errores de seguridad:** Todo debe funcionar sin intervención manual

---

## 📚 Referencias

### Guías del Proyecto
- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.1-empaquetado.md` — Empaquetado portable
- `.agents/rules/fase-9.2-ci-cd.md` — CI/CD y releases
- `.agents/workflows/13-fase9.3-seguridad-productiva.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección 7 (Seguridad y Producción)

### Recursos Externos
- [Caddy Documentation](https://caddyserver.com/docs/)
- [Caddy BasicAuth](https://caddyserver.com/docs/caddyfile/directives/basicauth)
- [UFW Essentials](https://www.digitalocean.com/community/tutorials/ufw-essentials-common-firewall-rules-and-commands)
- [Tailscale Documentation](https://tailscale.com/kb/)
- [Let's Encrypt](https://letsencrypt.org/how-it-works/)
- [OWASP Secure Headers](https://owasp.org/www-project-secure-headers/)