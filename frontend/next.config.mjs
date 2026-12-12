import path from "node:path";
import { fileURLToPath } from "node:url";

const API =process.env.API_URL || "http://127.0.0.1:8000";
const isDev = process.env.NODE_ENV !== "production";

// Tarayıcı güvenlik başlıkları (CSP, clickjacking, MIME sniffing koruması)
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self' data:",
  `connect-src 'self'${isDev ? " ws:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

/** @type {import('next').NextConfig} */
const nextConfig = {
  poweredByHeader: false,
  // Proje kökünü sabitle (üst klasördeki başka package-lock.json'un karışmasını önler)
  outputFileTracingRoot: path.dirname(fileURLToPath(import.meta.url)),
  // API aynı köken üzerinden proxy'lenir → çerez SameSite=Strict ile çalışır, CORS gerekmez
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Permissions-Policy", value: "geolocation=(), camera=(), microphone=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
