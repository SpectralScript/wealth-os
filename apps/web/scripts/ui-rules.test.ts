import { ESLint } from "eslint";
import { expect, it } from "vitest";

const eslint = new ESLint();
const feature = "src/features/research/demo.tsx";

async function violations(source: string, filePath = feature) {
  const [result] = await eslint.lintText(source, { filePath });
  expect(result.fatalErrorCount).toBe(0);
  return result.messages.filter(message => message.ruleId?.startsWith("no-restricted-"));
}

it("业务页复用页面、表单、反馈和语义色，基础组件可保留原生控件", async () => {
  expect(await violations(`
    import { WorkspacePage } from "@/components/layout/workspace-page";
    export const Demo = () => <WorkspacePage title="研究">
      <FieldLabel htmlFor="subject">标的</FieldLabel>
      <Input id="subject" className="border-border focus:ring-primary" />
      <LoadingState>正在读取</LoadingState>
    </WorkspacePage>;
  `)).toEqual([]);
  expect(await violations("export const Demo = () => <button />;", "src/components/ui/demo.tsx")).toEqual([]);
});

it.each([
  "<h1>研究</h1>", "<button />", "<tr />", "<dialog />", "<FieldLabel>标的</FieldLabel>",
  '<Input type="month" />', '<Input type={"date"} />', '<div className="hover:bg-[#123456]" />',
  '<div className="text-red-600" />', '<div className="space-y-3" />', '<div className="animate-pulse" />',
])("识别业务页面偏差 %s", async jsx => {
  expect(await violations("export const Demo = () => " + jsx)).toContainEqual(
    expect.objectContaining({ ruleId: "no-restricted-syntax" }),
  );
});

it.each([
  [feature, "@/components/layout/page-header"],
  [feature, "../../components/ui/label"],
  [feature, "@radix-ui/react-dialog"],
  [feature, "sonner"],
  ["src/components/ui/demo.tsx", "@/features/market/stock-list"],
  ["src/components/ui/demo.tsx", "../layout/workspace-page"],
  ["src/components/ui/demo.tsx", "@tanstack/react-query"],
])("检查 %s 的依赖边界 %s", async (filePath, moduleName) => {
  expect(await violations(`import { Demo } from "${moduleName}";`, filePath)).toContainEqual(
    expect.objectContaining({ ruleId: "no-restricted-imports" }),
  );
});
