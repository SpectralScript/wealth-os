import type { NextConfig } from "next";

const configuredApiTarget =
  process.env.API_INTERNAL_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8000";
const parsedApiTarget = new URL(configuredApiTarget);
if (!["http:", "https:"].includes(parsedApiTarget.protocol)) {
  throw new Error("API_INTERNAL_BASE_URL 必须使用 HTTP 或 HTTPS。");
}
if (parsedApiTarget.username || parsedApiTarget.password) {
  throw new Error("API_INTERNAL_BASE_URL 不能包含用户名或密码。");
}
const apiProxyTarget = parsedApiTarget.toString().replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // 开发比较会逐份校验相邻源码与固定制品，允许本地代理等待验真结果。
  ...(process.env.NODE_ENV === "development" ? { experimental: { proxyTimeout: 120_000 } } : {}),
  async rewrites() {
    return [
      {
        destination: `${apiProxyTarget}/:path*`,
        source: "/api-proxy/:path*",
      },
    ];
  },
  webpack: (config, { dev }) => {
    if (dev) {
      config.watchOptions = {
        ...config.watchOptions,
        ignored: [
          "**/.git/**",
          "**/.next/**",
          "**/node_modules/**",
          "**/.venv/**",
          "**/__pycache__/**",
          "**/.pytest_cache/**",
          "**/.ruff_cache/**",
          "**/.mypy_cache/**",
        ],
      };
    }

    return config;
  },
};

export default nextConfig;
