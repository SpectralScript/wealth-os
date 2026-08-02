import { existsSync, readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const webRoot = resolve(process.cwd());
const srcRoot = `${webRoot}/src`;
const workspaceRoot = `${srcRoot}/features/data-platform`;

const requiredRoutes = [
  "access/page.tsx",
  "assets/page.tsx",
  "assets/[assetKey]/page.tsx",
  "automations/page.tsx",
  "automations/[policyKey]/page.tsx",
  "quality/page.tsx",
  "quality/[issueId]/page.tsx",
  "runs/page.tsx",
  "runs/[runId]/page.tsx",
  "snapshots/page.tsx",
  "snapshots/[snapshotId]/page.tsx",
  "sources/page.tsx",
  "sources/[sourceId]/page.tsx",
] as const;

describe("G8 数据平台前端切换门禁", () => {
  it("完整提供正式工作台路由", () => {
    for (const route of requiredRoutes) {
      expect(existsSync(`${srcRoot}/app/(main)/data/${route}`), route).toBe(true);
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

  it("唯一目标 client 不调用旧 products/items 端点", () => {
    const client = readFileSync(`${srcRoot}/lib/api/data-platform.ts`, "utf8");

    expect(client).toContain('const DATA_PLATFORM_API_PREFIX = "/api/v1/data"');
    expect(client).not.toMatch(/["'`]\/(?:products|items)(?:[/"'`?]|$)/);
    expect(client).not.toContain("provider-catalog");
  });

  it("正式导航将数据管理收敛到外部数据源和标准数据", () => {
    const definitions = readFileSync(
      `${srcRoot}/components/layout/workflow-definitions.ts`,
      "utf8",
    );

    expect(definitions).toContain('href: "/data/sources"');
    expect(definitions).toContain('href: "/data/assets"');
    expect(definitions).not.toContain('href: "/data/access"');
    expect(definitions).toContain('aliases: ["automations", "runs", "quality", "snapshots", "access"]');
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
