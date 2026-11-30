import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "./dialog";

it("长表单的正文独立滚动，关闭按钮留在正文滚动区之外", async () => {
  render(
    <Dialog>
      <DialogTrigger>打开账单</DialogTrigger>
      <DialogContent size="form">
        <DialogHeader><DialogTitle>账单</DialogTitle><DialogDescription>核对流水</DialogDescription></DialogHeader>
        <p>账单明细</p>
      </DialogContent>
    </Dialog>,
  );
  fireEvent.click(screen.getByRole("button", { name: "打开账单" }));
  const dialog = screen.getByRole("dialog", { name: "账单" });
  const body = within(dialog).getByText("账单明细").closest('[data-slot="dialog-scroll"]');
  const close = within(dialog).getByRole("button", { name: "关闭" });
  expect(body).not.toBeNull();
  expect(body).not.toContainElement(close);
  fireEvent.click(close);
  expect(dialog).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("button", { name: "打开账单" })).toHaveFocus());
});
