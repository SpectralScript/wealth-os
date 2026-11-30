import { FlatCompat } from "@eslint/eslintrc";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const physicalUtility = String.raw`/(^|[\s:])(?:space-[xy]-|(?:bg|text|border|stroke|fill|ring|outline|from|via|to)-(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-[0-9])/`;

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    ignores: [".next/**", "next-env.d.ts"],
  },
  {
    files: ["src/{app,features,components/layout}/**/*.tsx"],
    ignores: ["**/*.test.tsx"],
    rules: {
      "no-restricted-syntax": ["error", {
        selector: ":matches(JSXOpeningElement, JSXSelfClosingElement)[name.name=/^(button|input|select|option|textarea|table|thead|tbody|th|td|label|hr)$/]",
        message: "复用 components/ui 中对应的控件、表格、标签或分隔组件。",
      }, {
        selector: `JSXAttribute[name.name='className'] :matches(Literal[value=${physicalUtility}], TemplateElement[value.raw=${physicalUtility}])`,
        message: "使用 gap 布局和语义配色，公共样式规范见 docs/development/frontend-ui.md。",
      }],
      "no-restricted-imports": ["error", {
        paths: [{ name: "@/components/ui/label", message: "表单标签统一使用 FieldLabel。" }],
      }],
    },
  },
];

export default eslintConfig;
