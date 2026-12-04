# ── STAGE 1: Build ──
# F26: Node 24 LTS (Node 20 sin parches desde abril de 2026)
FROM node:24.23.0-alpine AS builder
WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# ── STAGE 2: Runner ──
FROM node:24.23.0-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3002
ENV PORT=3002
ENV HOSTNAME="0.0.0.0"
# URLs del despliegue en tiempo de ejecución (las sirve /config.json):
#   AQUALITY_API_URL     origen del API ("" = mismo origen detrás de Caddy)
#   AQUALITY_MARTIN_URL  base de las teselas (p. ej. /tiles)
# Sin definir, se usan los valores de desarrollo (localhost:8000 y :3001).

CMD ["node", "server.js"]
