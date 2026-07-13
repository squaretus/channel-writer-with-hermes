const path = require("path");

/** @type {import('next').NextConfig} */
const nextConfig = {

  output: "standalone",

  outputFileTracingRoot: path.join(__dirname),
  async rewrites() {

    const backend = process.env.BACKEND_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

module.exports = nextConfig;
