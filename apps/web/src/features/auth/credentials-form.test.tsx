import { fireEvent, render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import { CredentialsForm } from "./credentials-form";

it("登录与注册表单在浏览器脚本就绪前禁用提交并使用 POST", () => {
  const markup = renderToStaticMarkup(<CredentialsForm submitLabel="登录" pendingLabel="正在登录…"
    error={null} pending={false} onSubmit={vi.fn()}>账户信息</CredentialsForm>);
  const document = new DOMParser().parseFromString(markup, "text/html");
  expect(document.querySelector("form")?.method).toBe("post");
  expect(document.querySelector("fieldset")?.disabled).toBe(true);
  expect(document.querySelector("button")?.disabled).toBe(true);
});

it("脚本就绪后的提交交由应用处理，提交期间避免重复处理", () => {
  const onSubmit = vi.fn();
  const form = (pending: boolean) => <CredentialsForm submitLabel="登录" pendingLabel="正在登录…"
    error={null} pending={pending} onSubmit={onSubmit}>账户信息</CredentialsForm>;
  const { rerender } = render(form(false));
  const submit = screen.getByRole<HTMLButtonElement>("button", { name: "登录" });
  expect(submit.disabled).toBe(false);
  expect(fireEvent.submit(submit.form!)).toBe(false);
  expect(onSubmit).toHaveBeenCalledTimes(1);
  rerender(form(true));
  expect(submit.disabled).toBe(true);
  fireEvent.submit(submit.form!);
  expect(onSubmit).toHaveBeenCalledTimes(1);
});
