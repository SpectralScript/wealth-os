import { existsSync, readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const webRoot = resolve(process.cwd());
const srcRoot = `${webRoot}/src`;
const workspaceRoot = `${srcRoot}/features/data-platform`;

const requiredRoutes = [
  "assets/page.tsx",
  "sources/page.tsx",
] as const;

const retiredRoutes = ["assets/[assetKey]/page.tsx"] as const;

describe("G8 数据平台前端切换门禁", () => {
  it("只提供数据源和标准数据路由", () => {
    for (const route of requiredRoutes) {
      expect(existsSync(`${srcRoot}/app/(main)/data/${route}`), route).toBe(true);
    }
    for (const route of retiredRoutes) {
      expect(existsSync(`${srcRoot}/app/(main)/data/${route}`), route).toBe(false);
    }
  });

  it("生产组件不导入旧 data feature、client 或手写旧类型", () => {
    const productionFiles = listProductionFiles(workspaceRoot);
    productionFiles.push(
      ...requiredRoutes.map(
        (route) => `${srcRoot}/app/(main)/data/${route}`,
      ),
      `${srcRoot}/lib/api/data-platform.ts`,
      `${srcRoot}/lib/data-platform-query-keys.ts`,
      `${srcRoot}/types/data-platform.ts`,
    );

    for (const file of productionFiles) {
      const source = readFileSync(file, "utf8");
      expect(source, file).not.toMatch(/from ["']@\/features\/data\//);
      expect(source, file).not.toMatch(/from ["']@\/lib\/api\/data["']/);
      expect(source, file).not.toMatch(/from ["']@\/types\/data["']/);
      expect(source, file).not.toMatch(/\b(?:DataItem|DataProduct)\b/);
    }
  });

  it("唯一目标 client 使用可精确审计的完整 API 路径", () => {
    const client = readFileSync(`${srcRoot}/lib/api/data-platform.ts`, "utf8");

    expect(client).toContain('"/api/v1/data/standard-items"');
    expect(client).toContain('"/api/v1/quant/data/snapshots"');
    expect(client).not.toContain("DATA_PLATFORM_API_PREFIX");
    expect(client).not.toContain("QUANT_RUNTIME_API_PREFIX");
    expect(client).not.toContain("apiPrefix");
    expect(client).not.toMatch(/["'`]\/(?:products|items)(?:[/"'`?]|$)/);
    expect(client).not.toContain("provider-catalog");
  });

  it("正式导航将数据管理收敛到数据源和标准数据", () => {
    const definitions = readFileSync(
      `${srcRoot}/components/layout/workflow-definitions.ts`,
      "utf8",
    );

    expect(definitions).toContain('href: "/data/sources"');
    expect(definitions).toContain('label: "数据源"');
    expect(definitions).toContain('href: "/data/assets"');
    expect(definitions).not.toContain('href: "/data/access"');
    expect(definitions).not.toMatch(/href: "\/data\/(?:automations|runs|quality|snapshots|access)"/);
    expect(definitions).not.toContain('aliases: ["automations", "runs", "quality", "snapshots", "access"]');
    expect(definitions).not.toMatch(/\/data\/(?:legacy|items|products)/);
  });
});

function listProductionFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = `${directory}/${entry.name}`;
    if (entry.isDirectory()) {
      return listProductionFiles(path);
    }
    if (!entry.name.endsWith(".tsx") || entry.name.endsWith(".test.tsx")) {
      return [];
    }
    return [path];
  });
}
