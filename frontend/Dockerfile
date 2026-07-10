FROM node:20-slim

WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# Next запекает rewrites() на build-time → BACKEND_URL нужен здесь (сервис всегда `backend`).
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=${BACKEND_URL}

COPY package.json package-lock.json* ./
RUN npm ci || npm install

COPY . .
RUN npm run build

EXPOSE 3000
ENV PORT=3000
CMD ["npm", "run", "start"]
