import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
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
