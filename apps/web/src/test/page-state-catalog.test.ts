import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import componentContractDocument from "./fixtures/wealth-os/page-state-catalog/component-contract.json";
import expectedDocument from "./fixtures/wealth-os/page-state-catalog/expected-contract.json";
import manifestDocument from "./fixtures/wealth-os/page-state-catalog/fixture-manifest.json";
import journeyDocument from "./fixtures/wealth-os/page-state-catalog/journeys.json";
import catalogDocument from "./fixtures/wealth-os/page-state-catalog/page-state-catalog.json";

type StateCode =
  | "LOADING"
  | "EMPTY"
  | "READY"
  | "WAITING_HUMAN"
  | "BLOCKED"
  | "FAILED"
  | "RECOVERY";

type PrimaryAction = {
  label: string;
  target: string;
  kind: string;
};

type PageState = {
  code: StateCode;
  title: string;
  primary_action: PrimaryAction | null;
  fixture_ref: string | null;
  expected: string;
};

type ResponsiveVariant = {
  pattern: string;
  content_order: string[];
  primary_action_placement: string;
  high_risk_behavior?: string;
};

type Surface = {
  key: string;
  canonical_entry: string;
  current_availability: string;
  current_entries: string[];
  fact_owner: string;
  requirement_ids: string[];
  implementation_stages: string[];
  data_contract: string[];
  responsive: {
    desktop: ResponsiveVariant;
    narrow: ResponsiveVariant;
  };
  states: PageState[];
};

const catalog = catalogDocument as unknown as {
  state_codes: StateCode[];
  viewport_ids: string[];
  surfaces: Surface[];
};
const components = componentContractDocument as unknown as {
  allowed_components: string[];
  state_patterns: Record<
    StateCode,
    {
      required_components: string[];
      requires_primary_action: boolean;
      announcement: string;
    }
  >;
  responsive_patterns: Record<
    string,
    {
      viewport: { width: number; height: number };
      interaction_scope: string;
      table_behavior: string;
    }
  >;
  accessibility: Record<string, string | number | boolean>;
  prohibited_patterns: string[];
};
const journeys = journeyDocument as unknown as {
  journeys: Array<{
    id: string;
    fixture_refs: string[];
    desktop_steps: Array<{ surface: string; state: StateCode; action: string }>;
    narrow_steps: Array<{ surface: string; state: StateCode; action: string }>;
    completion: string;
  }>;
};

const expectedStates: StateCode[] = [
  "LOADING",
  "EMPTY",
  "READY",
  "WAITING_HUMAN",
  "BLOCKED",
  "FAILED",
  "RECOVERY",
];
const expectedEntries = new Map([
  ["HOME", "/home"],
  ["MARKET", "/market/overview"],
  ["DATA", "/data/assets"],
  ["RESEARCH", "/research/projects"],
  ["QUANT", "/quant/projects"],
  ["PORTFOLIO", "/portfolio/accounts"],
  ["RISK", "/risk/issues"],
  ["DECISIONS", "/decisions/proposals"],
  ["REVIEWS", "/reviews/decisions"],
  ["TASKS", "/tasks/attention"],
  ["SETTINGS", "/settings/onboarding"],
  ["AI", "global://ai-drawer"],
]);
const fixtureRoot = resolve(process.cwd(), "src/test/fixtures/wealth-os/page-state-catalog");

describe("fixture-page-state-catalog-v1 核心页面状态清单", () => {
  it("按最终 IA 覆盖十一个一级入口和全局 AI", () => {
    expect(catalog.surfaces).toHaveLength(12);
    expect(new Map(catalog.surfaces.map((surface) => [surface.key, surface.canonical_entry]))).toEqual(
      expectedEntries,
    );
  });

  it("把完整基础框架登记为当前已上线入口", () => {
    const planned = catalog.surfaces
      .filter((surface) => surface.current_availability === "PLANNED")
      .map((surface) => surface.key);
    const existing = catalog.surfaces
      .filter((surface) => surface.current_availability === "EXISTING")
      .map((surface) => surface.key);

    expect(planned).toEqual([]);
    expect(existing).toEqual([
      "HOME",
      "MARKET",
      "DATA",
      "RESEARCH",
      "QUANT",
      "PORTFOLIO",
      "RISK",
      "DECISIONS",
      "REVIEWS",
      "TASKS",
      "SETTINGS",
    ]);
    expect(catalog.surfaces.find((surface) => surface.key === "MARKET")?.current_entries).toEqual([
      "/market/overview",
      "/market/indices",
      "/market/instruments",
    ]);
    expect(catalog.surfaces.find((surface) => surface.key === "TASKS")?.current_entries).toEqual([
      "/tasks/[workspace]",
      "/tasks/runs",
    ]);
    expect(catalog.surfaces.find((surface) => surface.key === "AI")?.current_entries).toEqual([]);
  });

  it("每个表面按相同顺序覆盖七种正式状态", () => {
    expect(catalog.state_codes).toEqual(expectedStates);
    expect(catalog.surfaces.flatMap((surface) => surface.states)).toHaveLength(84);
    expect(
      catalog.surfaces.every(
        (surface) => JSON.stringify(surface.states.map((state) => state.code)) === JSON.stringify(expectedStates),
      ),
    ).toBe(true);
  });

  it("加载态无伪动作，其余状态都有真实下一步", () => {
    for (const surface of catalog.surfaces) {
      for (const state of surface.states) {
        if (state.code === "LOADING") {
          expect(state.primary_action).toBeNull();
          expect(state.fixture_ref).toBeNull();
          continue;
        }
        expect(state.primary_action?.label).toBeTruthy();
        expect(state.primary_action?.kind).toBeTruthy();
        expect(state.primary_action?.target).toMatch(/^(\/|ai:\/\/)/);
        expect(state.fixture_ref).toMatch(
          /^fixture-(representative-portfolio|import-failures|research-project|quant-project|decision-review)-v1$/,
        );
      }
    }
  });

  it("桌面与窄屏保留相同内容，只允许调整顺序", () => {
    for (const surface of catalog.surfaces) {
      expect(new Set(surface.responsive.desktop.content_order)).toEqual(
        new Set(surface.responsive.narrow.content_order),
      );
      expect(surface.responsive.desktop.pattern).toBe("desktop-workspace");
      expect(surface.responsive.narrow.pattern).toBe("narrow-review");
      expect(surface.responsive.narrow.high_risk_behavior).toBeTruthy();
    }
  });

  it("冻结桌面与窄屏验收尺寸和职责", () => {
    expect(catalog.viewport_ids).toEqual(["desktop-workspace", "narrow-review"]);
    expect(components.responsive_patterns["desktop-workspace"].viewport).toEqual({
      width: 1440,
      height: 900,
    });
    expect(components.responsive_patterns["narrow-review"].viewport).toEqual({
      width: 390,
      height: 844,
    });
    expect(components.responsive_patterns["desktop-workspace"].interaction_scope).toBe(
      "full_workflow",
    );
    expect(components.responsive_patterns["narrow-review"].interaction_scope).toBe(
      "review_remind_low_risk_confirm",
    );
  });

  it("窄屏表格降级为摘要列表并保留详情入口", () => {
    expect(components.responsive_patterns["narrow-review"].table_behavior).toBe(
      "summary_list_with_detail_link",
    );
    expect(components.prohibited_patterns).toContain("hidden_high_risk_evidence_on_narrow");
    expect(components.prohibited_patterns).toContain(
      "horizontal_scroll_as_only_access_to_information",
    );
  });

  it("状态模式只组合允许的 shadcn UI 组件", () => {
    const allowed = new Set(components.allowed_components);
    for (const state of expectedStates) {
      expect(components.state_patterns[state].required_components.length).toBeGreaterThan(0);
      expect(
        components.state_patterns[state].required_components.every((component) => allowed.has(component)),
      ).toBe(true);
      expect(["off", "polite", "assertive"]).toContain(
        components.state_patterns[state].announcement,
      );
    }
  });

  it("状态动作要求和组件模式保持一致", () => {
    for (const surface of catalog.surfaces) {
      for (const state of surface.states) {
        expect(state.primary_action !== null).toBe(
          components.state_patterns[state.code].requires_primary_action,
        );
      }
    }
  });

  it("满足触控、键盘、焦点和非颜色状态可访问性", () => {
    expect(components.accessibility.minimum_touch_target_css_px).toBe(44);
    expect(components.accessibility.keyboard_reachable).toBe(true);
    expect(components.accessibility.visible_focus).toBe(true);
    expect(components.accessibility.status_not_color_only).toBe(true);
    expect(components.accessibility.dialog_focus_return).toBe(true);
  });

  it("需求和事实 owner 在核心表面间没有重复归属", () => {
    const requirements = catalog.surfaces.flatMap((surface) => surface.requirement_ids);

    expect(requirements).toHaveLength(67);
    expect(new Set(requirements).size).toBe(67);
    expect(catalog.surfaces.every((surface) => surface.fact_owner && surface.data_contract.length >= 5)).toBe(
      true,
    );
  });

  it("五条旅程同时覆盖桌面、窄屏和五类代表性 fixture 证据", () => {
    const surfaces = new Set(catalog.surfaces.map((surface) => surface.key));
    const states = new Set(expectedStates);
    const fixtureRefs = new Set(journeys.journeys.flatMap((journey) => journey.fixture_refs));

    expect(journeys.journeys).toHaveLength(5);
    expect(fixtureRefs).toEqual(
      new Set(["fixture-representative-portfolio-v1", "fixture-import-failures-v1", "fixture-research-project-v1", "fixture-quant-project-v1", "fixture-decision-review-v1"]),
    );
    for (const journey of journeys.journeys) {
      expect(journey.desktop_steps.length).toBeGreaterThan(0);
      expect(journey.narrow_steps.length).toBeGreaterThan(0);
      expect(journey.completion).toBeTruthy();
      expect(
        [...journey.desktop_steps, ...journey.narrow_steps].every(
          (step) => surfaces.has(step.surface) && states.has(step.state) && step.action,
        ),
      ).toBe(true);
    }
  });

  it("产品边界禁止前端权威计算、状态越权和外部订单", () => {
    expect(Object.values(expectedDocument.product_boundaries)).toEqual([
      false,
      false,
      false,
      false,
      false,
    ]);
    expect(components.prohibited_patterns).toContain("automatic_business_approval");
    expect(components.prohibited_patterns).toContain("automatic_broker_order");
    expect(components.prohibited_patterns).toContain(
      "front_end_authoritative_financial_calculation",
    );
  });

  it("manifest 固定全部设计 fixture 的 SHA-256", () => {
    expect(Object.keys(manifestDocument.files).sort()).toEqual([
      "README.md",
      "component-contract.json",
      "expected-contract.json",
      "journeys.json",
      "page-state-catalog.json",
    ]);
    for (const [relative, expectedHash] of Object.entries(manifestDocument.files)) {
      const actualHash = createHash("sha256")
        .update(readFileSync(resolve(fixtureRoot, relative)))
        .digest("hex");
      expect(actualHash).toBe(expectedHash);
    }
  });
});
