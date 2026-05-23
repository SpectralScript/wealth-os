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

  it("Tailwind 内容扫描相对配置文件解析，避免从仓库根目录启动时丢失 utilities", () => {
    const tailwindConfig = readFileSync(
      join(process.cwd(), "tailwind.config.ts"),
      "utf8",
    );

    expect(tailwindConfig).toContain("content: {");
    expect(tailwindConfig).toContain("relative: true");
    expect(tailwindConfig).toContain("files: [");
  });

  it("全局样式入口显式绑定 Tailwind 配置，避免开发模式回退到默认配置", () => {
    const globalsCss = readFileSync(
      join(process.cwd(), "src/app/globals.css"),
      "utf8",
    );

    expect(globalsCss).toContain('@config "../../tailwind.config.ts";');
  });

  it("PostCSS 显式加载 web 包内的 Tailwind 配置", () => {
    const postcssConfig = readFileSync(
      join(process.cwd(), "postcss.config.mjs"),
      "utf8",
    );

    expect(postcssConfig).toContain("tailwindConfigPath");
    expect(postcssConfig).toContain("tailwind.config.ts");
    expect(postcssConfig).toContain("tailwindcss: {");
    expect(postcssConfig).toContain("config: tailwindConfigPath");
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
