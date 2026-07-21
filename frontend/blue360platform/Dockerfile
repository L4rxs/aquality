# =============================================================================
# AQUALITY v10.5.1 - Dockerfile Frontend Hub (Next.js Standalone)
# =============================================================================
# NOTA: Este Dockerfile asume que el build de Next.js (.next/standalone) 
# ya fue generado localmente usando `npm run build` en el host.
# Esto evita problemas de red (ETIMEDOUT) en Docker Desktop para Windows al ejecutar `npm ci`.

FROM node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

# Crear usuario no-root para seguridad
RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs

# Copiar assets públicos directamente desde el host
COPY public ./public

# Copiar el standalone output de Next.js generado localmente
COPY --chown=nextjs:nodejs .next/standalone ./
COPY --chown=nextjs:nodejs .next/static ./.next/static

# Cambiar a usuario no-root
USER nextjs

# Exponer puerto
EXPOSE 3002

# Variables de runtime
ENV PORT=3002
ENV HOSTNAME="0.0.0.0"
# API URL para cliente-side (puede sobrescribirse en docker-compose)
ENV NEXT_PUBLIC_API_URL=http://localhost:8000

# Comando de inicio
CMD ["node", "server.js"]
