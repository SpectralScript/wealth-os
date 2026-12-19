import { FlatCompat } from "@eslint/eslintrc";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const physicalUtility = String.raw`/(^|[\s:])(?:space-[xy]-|animate-pulse|(?:bg|text|border|stroke|fill|ring|outline|from|via|to)-\[#|(?:bg|text|border|stroke|fill|ring|outline|from|via|to)-(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-[0-9])/`;

const labelRestriction = { name: "@/components/ui/label", message: "表单标签统一使用 FieldLabel。" };

const businessImports = {
  paths: [
    { name: "sonner", message: "业务通知使用公共 useNotifications，沿用全站反馈方式。" },
  ],
  patterns: [{
    group: ["@radix-ui/*", "radix-ui", "**/ui/label"],
    message: "请从 components/ui 使用项目已适配的控件与字段。",
  }],
};

const uiSyntax = [
  {
    selector: ":matches(JSXOpeningElement, JSXSelfClosingElement)[name.name=/^(button|input|select|option|textarea|table|thead|tbody|tfoot|tr|th|td|caption|label|hr|dialog|optgroup)$/]",
    message: "复用 components/ui 中对应的控件、表格、标签或分隔组件。",
  }, {
    selector: "JSXOpeningElement[name.name='FieldLabel']:not(:has(> JSXAttribute[name.name='htmlFor'][value]))",
    message: "FieldLabel 必须通过 htmlFor 关联控件，也可直接使用 InputField 等组合字段。",
  }, {
    selector: "JSXOpeningElement[name.name='Input'] > JSXAttribute[name.name='type'] Literal[value=/^(date|month)$/]",
    message: "日期和月份请使用 DatePickerField、DatePicker 或 MonthPicker。",
  }, {
    selector: `JSXAttribute[name.name='className'] :matches(Literal[value=${physicalUtility}], TemplateElement[value.raw=${physicalUtility}])`,
    message: "布局用 gap，颜色用语义变量，加载占位用 Skeleton。详见 docs/development/frontend-ui.md。",
  },
];

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    ignores: [".next/**", "next-env.d.ts"],
  },
  {
    files: ["src/components/{layout,visualization}/**/*.tsx", "src/app/not-found.tsx"],
    ignores: ["**/*.test.tsx"],
    rules: {
      "no-restricted-syntax": ["error", ...uiSyntax],
      "no-restricted-imports": ["error", {
        paths: [labelRestriction],
      }],
    },
  },
  {
    files: ["src/features/**/*.{ts,tsx}", "src/app/**/*.{ts,tsx}"],
    ignores: ["**/*.test.*", "src/app/not-found.tsx"],
    rules: {
      "no-restricted-imports": ["error", {
        ...businessImports,
        patterns: [...businessImports.patterns, {
          group: ["**/layout/page-header"],
          message: "完整业务页统一使用 WorkspacePage，看板使用 WorkspaceBoardFrame。",
        }],
      }],
      "no-restricted-syntax": ["error", ...uiSyntax, {
        selector: "JSXOpeningElement[name.name='h1']",
        message: "业务页的一级标题由 WorkspacePage 或 WorkspaceBoardFrame 提供。",
      }],
    },
  },
  {
    files: ["src/components/ui/**/*.{ts,tsx}"],
    ignores: ["**/*.test.*"],
    rules: {
      "no-restricted-imports": ["error", {
        patterns: [{
          group: ["**/features/**", "**/app/**", "**/layout/**", "**/visualization/**", "@tanstack/react-query"],
          message: "基础组件不得依赖页面、业务模块、布局、图表或业务查询。请由调用方传入数据和操作。",
        }],
      }],
    },
  },
];

export default eslintConfig;
