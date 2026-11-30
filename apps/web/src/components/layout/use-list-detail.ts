"use client";

import { useRef, useState } from "react";

type Pane = "list" | "detail";

export function useListDetail(initialPane: Pane = "list") {
  const [pane, setPane] = useState(initialPane);
  const listRef = useRef<HTMLElement>(null);
  const detailRef = useRef<HTMLElement>(null);

  function openPane(next: Pane, moveFocus = true) {
    setPane(next);
    if (moveFocus && !window.matchMedia("(min-width: 1280px)").matches) {
      const target = next === "list" ? listRef : detailRef;
      requestAnimationFrame(() => {
        target.current?.focus({ preventScroll: true });
        target.current?.scrollIntoView({ block: "start" });
      });
    }
  }

  return { pane, openPane, listRef, detailRef };
}
