import { fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { expect, it } from "vitest";

import { DatePickerField } from "./date-picker-field";
import { FieldGroup } from "./field";
import { InputField, TextareaField } from "./input-field";
import { SelectField } from "./select-field";

it("组合字段保留表单提交、外部提示、焦点和校验语义", () => {
  const ref = createRef<HTMLInputElement>();
  const { container } = render(
    <form>
      <p id="scope">仅模拟账户</p>
      <FieldGroup layout="pair">
        <InputField
          label="本金"
          ref={ref}
          name="capital"
          id="amount"
          required
          aria-invalid
          aria-describedby="scope"
          description="单位为元"
        />
        <TextareaField label="备注" disabled name="note" defaultValue="暂停" />
      </FieldGroup>
    </form>,
  );
  const input = screen.getByLabelText("本金");
  expect(ref.current).toBe(input);
  expect(input.getAttribute("aria-describedby")).toBe("scope " + screen.getByText("单位为元").id);
  expect(input.closest('[data-slot="field"]')?.getAttribute("data-invalid")).toBe("true");
  fireEvent.change(input, { target: { value: "1500" } });
  const payload = new FormData(container.querySelector("form")!);
  expect(payload.get("capital")).toBe("1500");
  expect(payload.has("note")).toBe(false);
});

it("自动生成的字段标识互不冲突，日期与下拉选择均可按标签定位", () => {
  render(
    <FieldGroup layout="triple">
      <InputField label="名称" />
      <SelectField label="类型" value="cash" options={{ cash: "现金" }} onChange={() => {}} />
      <DatePickerField label="日期" value="" onChange={() => {}} description="按交易日选择" />
    </FieldGroup>,
  );
  const fields = ["名称", "类型", "日期"].map((label) => screen.getByLabelText(label));
  expect(new Set(fields.map((field) => field.id)).size).toBe(3);
  expect(fields.every((field) => field.id)).toBe(true);
  expect(fields[2].getAttribute("aria-describedby")).toBe(screen.getByText("按交易日选择").id);
});

it("日历只开放指定记录，允许跨月选择并保留日期短注", async () => {
  const changes: string[] = [];
  render(
    <DatePickerField
      label="记录日期"
      value="2026-12-02"
      availableDates={["2026-12-02", "2026-11-26", "2026-11-24"]}
      minDate="2026-11-25"
      dayNotes={new Map([["2026-11-26", "3 笔"]])}
      onChange={day => changes.push(day)}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "记录日期" }));
  fireEvent.click(await screen.findByRole("button", { name: "上个月" }));
  const missing = await screen.findByRole("button", { name: "2026-11-25" });
  expect(missing.hasAttribute("disabled")).toBe(true);
  expect(screen.getByRole("button", { name: "2026-11-24" }).hasAttribute("disabled")).toBe(true);
  const valid = screen.getByRole("button", { name: "2026-11-26" });
  expect(valid.textContent).toContain("3 笔");
  fireEvent.click(valid);
  expect(changes).toEqual(["2026-11-26"]);
});
