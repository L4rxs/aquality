# Rule: Seguridad Frontend & Auth
- JWT NUNCA en localStorage/sessionStorage
- Cookies: httpOnly, Secure, SameSite=Lax, Path=/api/v1/auth
- CSRF: token ligero en header o double-submit cookie
- CORS: whitelist estricta (`app.local`, `app.tudominio.com`)
- RBAC: frontend oculta rutas por rol, backend valida en cada endpoint
- No secrets, keys o URLs internas en bundle frontend
- HTTPS obligatorio en prod; mkcert/Tailscale en dev
- Sanitizar inputs, escapar HTML, validar bbox numérico
- Content-Security-Policy estricto en Nginx/Caddy