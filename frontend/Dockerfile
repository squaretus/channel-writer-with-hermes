# --- Stage 1: builder -------------------------------------------------------
FROM node:20-slim AS builder

WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# Next запекает rewrites() на build-time → BACKEND_URL нужен здесь (сервис всегда `backend`).
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=${BACKEND_URL}

# Слой зависимостей — кэшируется отдельно от исходников.
COPY package.json package-lock.json* ./
RUN npm ci

COPY . .
# Гарантируем наличие public/ (сейчас каталога нет) — иначе COPY в runner-стейдж упадёт.
RUN mkdir -p public && npm run build

# --- Stage 2: runner (минимальный образ на standalone-выводе) ---------------
FROM node:20-slim AS runner

WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
# rewrites() читают BACKEND_URL и в рантайме — прокидываем в runner тоже.
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=${BACKEND_URL}

# standalone-вывод Next: самодостаточный server.js + только нужные node_modules.
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

# non-root: у образа node есть встроенный пользователь `node` (uid 1000). Общих rw-томов
# у фронта нет → права не конфликтуют с другими контейнерами.
USER node

EXPOSE 3000
CMD ["node", "server.js"]
