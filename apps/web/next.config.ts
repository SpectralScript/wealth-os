import { resolve } from "node:path";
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
  ...(process.env.NODE_ENV === "development" ? {
    turbopack: { root: resolve(__dirname, "../..") },
    // 保留 Webpack 开发模式最近编译的工作区，减少跨模块巡检时的重编译。
    onDemandEntries: { maxInactiveAge: 5 * 60_000, pagesBufferLength: 18 },
    // 开发比较会逐份校验相邻源码与固定制品，允许本地代理等待验真结果。
    experimental: { proxyTimeout: 120_000 },
  } : {}),
  async redirects() {
    // 保留旧收藏夹中的账户、批次和评估参数。仅合并已有承接页面的入口。
    return Object.entries({
      "/research/watchlists": "/market/watchlist",
      "/quant/projects": "/quant/experiments",
      "/quant/projects/new": "/quant/experiments",
      "/quant/models": "/quant/experiments",
      "/quant/artifacts": "/tasks/runs",
      "/portfolio/positions": "/portfolio/accounts",
      "/portfolio/targets": "/decisions/proposals",
      "/decisions/reconciliation": "/decisions/external-facts",
      "/risk/exceptions": "/risk/exposures",
      "/risk/issues": "/risk/exposures",
      "/risk/alerts": "/risk/exposures",
      "/reviews/periodic": "/reviews/decisions",
      "/reviews/actions": "/reviews/decisions",
      "/reviews/attribution": "/portfolio/performance",
      "/tasks/notifications": "/tasks/attention",
      "/settings/onboarding": "/home",
      "/settings/system": "/tasks/overview",
      "/settings/connections": "/data/sources",
    }).map(([source, destination]) => ({ source, destination, permanent: false }));
  },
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
