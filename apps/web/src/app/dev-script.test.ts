import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

describe("前端开发脚本", () => {
  it("通过稳定的启动脚本运行 Next.js，避免 workspace 启动时路由 manifest 为空", () => {
    const packageJson = JSON.parse(
      readFileSync(join(process.cwd(), "package.json"), "utf8"),
    ) as { scripts: Record<string, string> };

    expect(packageJson.scripts.dev).toBe("node scripts/next-dev.mjs");
  });

  it("从仓库根目录显式指定 web 项目目录启动开发服务", () => {
    const script = readFileSync(
      join(process.cwd(), "scripts/next-dev.mjs"),
      "utf8",
    );

    expect(script).toContain('process.chdir(repoRoot)');
    expect(script).toContain('PWD: repoRoot');
    expect(script).toContain('INIT_CWD: repoRoot');
    expect(script).toContain('WATCHPACK_POLLING');
    expect(script).toContain('[nextCli, "dev", webProjectArg');
    expect(script).toContain('relative(repoRoot, webDir)');
  });

  it("开发服务忽略后端虚拟环境和缓存目录，避免监听无关文件导致路由 manifest 为空", () => {
    const nextConfig = readFileSync(
      join(process.cwd(), "next.config.ts"),
      "utf8",
    );

    expect(nextConfig).toContain('"**/.venv/**"');
    expect(nextConfig).toContain('"**/__pycache__/**"');
    expect(nextConfig).toContain('"**/.pytest_cache/**"');
    expect(nextConfig).toContain("config.watchOptions");
  });
});
