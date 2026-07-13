const path = require("path");

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Standalone-вывод: самодостаточный server.js + минимальные node_modules (prod Docker-образ).
  output: "standalone",
  // Корень трейсинга = папка фронта (в монорепо есть внешние lockfile'ы).
  outputFileTracingRoot: path.join(__dirname),
  async rewrites() {
    // Проксируем /api → backend, чтобы CORS в норме не мешал (как rewrites в blik).
    const backend = process.env.BACKEND_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

module.exports = nextConfig;
