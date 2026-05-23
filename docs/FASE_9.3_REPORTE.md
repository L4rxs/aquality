# Reporte de Cierre Técnico — Fase 9.3: Seguridad Productiva

BlueMetrics ha sido blindado perimetralmente para su puesta en marcha en entornos de producción municipal reales. Este documento detalla la implementación de la estrategia de **Defensa en Profundidad de 3 Capas**, las mejoras de seguridad en el backend y los mecanismos de automatización operacional.

---

## 🔒 1. Arquitectura de Defensa en Profundidad (3 Capas)

Hemos implementado tres capas de seguridad independientes que eliminan los vectores de ataque perimetrales y protegen los servicios administrativos frente a accesos no autorizados.

```mermaid
graph TD
    subgraph Internet Pública
        HTTP[HTTP Puerto 80] -->|Redirección Forzada| HTTPS[HTTPS Puerto 443]
        SSH_Pub[SSH Puerto 22] -->|❌ BLOQUEADO| UFW[Capa 1: Firewall UFW]
    end

    subgraph Capa 1: UFW [Filtro de Puertos]
        HTTPS --> Caddy[Capa 2: Caddy Proxy]
    end

    subgraph Capa 2: Caddy [Proxy Reverso + SSL + BasicAuth]
        Caddy -->|/api/*| API[FastAPI API :8000]
        Caddy -->|/| Web[Vite Frontend :80]
        Caddy -->|/grafana| Auth[BasicAuth: Bcrypt] --> Grafana[Grafana :3000]
        Caddy -->|/kuma| Auth --> Kuma[Uptime Kuma :3001]
        Caddy -->|/mlflow| Auth --> MLflow[MLflow :5000]
    end

    subgraph Capa 3: Tailscale [VPN Privada]
        Operator[Operador / Planta] -->|Túnel WireGuard Cifrado| VPN_Interface((tailscale0))
        VPN_Interface -->|Permitido SSH| SSH_Srv[SSH Server :22]
        VPN_Interface -->|Acceso Privado| Caddy
    end
```

### Capa 1: Firewall Restrictivo (UFW)
- **Política por Defecto:** Denegar todo tráfico entrante (`default deny incoming`).
- **Puertos Públicos Abiertos:** Únicamente puertos `80` (HTTP) y `443` (HTTPS) para el tráfico web legítimo.
- **Acceso Administrativo Cerrado:** El puerto de SSH (`22`) está completamente cerrado al tráfico público, previniendo ataques de fuerza bruta y escaneos de red.
- **Script Automatizado:** `scripts/setup-ufw.sh` provisiona y activa el cortafuegos con advertencias interactivas previniendo desconexiones accidentales.

### Capa 2: Proxy Reverso y SSL/TLS Hermético (Caddy)
- **Redirección Forzada:** Todo tráfico HTTP (puerto 80) se enruta automáticamente y con codificación HSTS a HTTPS (puerto 443).
- **Enfoque Híbrido de Certificados:**
  - **Desarrollo/Pruebas Locales:** Caddy activa `local_certs` para auto-firmar un certificado SSL válido para `https://localhost` mediante su CA interna, permitiendo validar la pila de seguridad localmente.
  - **Producción:** Al definir la variable `${DOMAIN}` en el archivo de entorno `.env.caddy`, Caddy solicita, valida e instala automáticamente certificados SSL de confianza mediante **Let's Encrypt** o **ZeroSSL** vía HTTP/DNS solver.
- **BasicAuth en Servicios Internos:** Grafana, Uptime Kuma y MLflow están protegidos por BasicAuth con hashes de contraseñas de alta entropía cifrados con `bcrypt`. El script `scripts/install-caddy.sh` facilita la generación de estos hashes interactivamente usando la utilidad nativa `caddy hash-password`.

### Capa 3: VPN Privada (Tailscale)
- **Túnel Cifrado:** Todo el acceso administrativo se realiza a través de un túnel VPN Wireguard de confianza.
- **SSH Restringido:** El servidor SSH nativo se configura para escuchar exclusivamente a través de la interfaz virtual privada `tailscale0`. Ninguna dirección IP pública externa puede alcanzar el prompt de login SSH.
- **Script Automatizado:** `scripts/setup-tailscale.sh` instala Tailscale, registra el host, y realiza el binding exclusivo del demonio SSH a la interfaz virtual VPN de forma segura.

---

## ⚙️ 2. Seguridad de Aplicación (Backend Hardening)

Hemos endurecido las políticas del backend de FastAPI para prevenir secuestros de sesión y abusos de API:

1. **Endurecimiento de Cookies de Sesión (`auth.py`):**
   - **`httponly=True`**: Protege la cookie del token JWT (`access_token`) haciéndola invisible para Javascript del lado del cliente, previniendo ataques de robo de sesión a través de vulnerabilidades XSS.
   - **`secure=settings.app_env == "production"`**: Exige canal seguro cifrado HTTPS en entornos productivos. En desarrollo local con HTTP, se desactiva automáticamente para facilitar el testeo dinámico.
   - **`samesite="strict"`**: En producción, restringe el envío de la cookie únicamente a peticiones originadas desde el mismo dominio, eliminando por completo el vector de ataque por falsificación de petición en sitios cruzados (CSRF). En desarrollo local se relaja a `"lax"` para simplificar las pruebas del cliente React.
   - **Expiración Dinámica:** La duración de la cookie se asocia directamente a `settings.jwt_expiry_hours`.

2. **CORS Estricto por Entorno (`main.py`):**
   - Se erradicó por completo el wildcard de orígenes permisivo `["*"]`.
   - Se lee dinámicamente el listado de dominios autorizados desde la variable de entorno `CORS_ORIGINS`.
   - Se restringen los métodos HTTP permitidos a un set explícito (`GET`, `POST`, `PUT`, `DELETE`, `PATCH`) y las cabeceras HTTP de control (`Authorization`, `Content-Type`), limitando la superficie de exploración y explotación de endpoints.

---

## 🔄 3. Automatización operacional: Rotación de Credenciales

Para cumplir con las directivas de seguridad corporativa, hemos creado la utilidad interactiva `scripts/rotate-secrets.sh`:

- **Backup Automatizado:** Respalda el `.env` actual en un directorio privado seguro `/var/backups/bluemetrics/` con una marca de tiempo inmutable.
- **Confirmación Obligatoria:** Requiere la palabra clave exacta `"ROTAR"` para evitar ejecuciones accidentales.
- **Generadores de Alta Entropía:** Utiliza `openssl rand` para generar nuevas contraseñas seguras y llaves criptográficas de 32 bytes libres de caracteres conflictivos en URLs de conexión.
- **Actualización Atómica:** Actualiza atómicamente en `.env` los valores de:
  - `SECRET_KEY` (JWT)
  - `POSTGRES_PASSWORD` (Base de Datos)
  - `GF_SECURITY_ADMIN_PASSWORD` / `GRAFANA_ADMIN_PASSWORD` (Grafana)
  - `DATABASE_URL` y `DATABASE_URL_HOST` (Urls de conexión, preservando dinámicamente los usuarios originales de PostgreSQL).
- **Reinicio Automático:** Apaga y vuelve a levantar el stack de contenedores Docker Compose de forma limpia para aplicar de inmediato los nuevos secretos.

---

## 🧪 4. Resultados de la Verificación Técnica

### A. Auditoría de Sintaxis Bash (Git Bash)
Se validó la sintaxis completa de todos los scripts creados mediante análisis estático syntax-checking (`bash -n`):
- `scripts/install-caddy.sh` ── **Sintaxis Correcta (100% OK)**
- `scripts/setup-ufw.sh` ────── **Sintaxis Correcta (100% OK)**
- `scripts/setup-tailscale.sh` ── **Sintaxis Correcta (100% OK)**
- `scripts/rotate-secrets.sh` ─── **Sintaxis Correcta (100% OK)**

### B. Pruebas Unitarias del Backend (Pytest)
Ejecución exitosa de la suite completa de pruebas unitarias en entorno aislado para asegurar regresiones cero:
- **Estado:** ✅ **105 Tests PASSED (100% OK)**
- **Verificación de Cookies:** Se verificó que las respuestas del endpoint de autenticación inyectan cookies JWT cifradas con los flags configurados adecuadamente según el entorno.

---

## 📁 5. Entregables de la Fase 9.3

- **[Caddyfile](file:///c:/Users/victo/Videos/gemelo-hidraulico/Caddyfile):** Proxy reverso parametrizado con SSL automático y BasicAuth.
- **[.env.caddy](file:///c:/Users/victo/Videos/gemelo-hidraulico/.env.caddy):** Variables de entorno del proxy reverso.
- **[scripts/install-caddy.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/install-caddy.sh):** Instalador automatizado y generador de hash bcrypt.
- **[scripts/setup-ufw.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/setup-ufw.sh):** Cortafuegos perimetral restrictivo.
- **[scripts/setup-tailscale.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/setup-tailscale.sh):** Red virtual administrativa SSH protegida.
- **[scripts/rotate-secrets.sh](file:///c:/Users/victo/Videos/gemelo-hidraulico/scripts/rotate-secrets.sh):** Automatización de rotación de contraseñas.
