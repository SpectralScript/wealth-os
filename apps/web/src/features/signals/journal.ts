"use client";

import { useEffect, useState } from "react";
import { stockSymbol } from "./context";

type Action = "read" | "follow" | "mute" | "reset";
export type Entry = { version?: number; code: string; symbol: string; day: string; batch: string; stage: string };
type Mark = Entry & { action: Action; at: string };

export const eventKey = (e: Entry) =>
  JSON.stringify([e.code, stockSymbol(e.symbol), e.day, e.batch, e.stage, e.version]);
export function marksFor(marks: Mark[], event: Entry) {
  const key = eventKey(event);
  const related = marks.filter(
    (m) => m.code === event.code && stockSymbol(m.symbol) === stockSymbol(event.symbol),
  );
  const exact = related.find((m) => eventKey(m) === key);
  const previous = related
    .filter((m) => m.version === event.version && m.day < event.day)
    .sort((a, b) => b.day.localeCompare(a.day))[0];
  const following =
    related.find((m) => m.day <= event.day && m.action !== "read" && m.action !== "mute")?.action === "follow";
  const status = exact
    ? { read: "已读", follow: "跟踪中", mute: "已忽略", reset: "待查看" }[exact.action]
    : previous
      ? previous.stage !== event.stage
        ? "阶段变化"
        : "再次命中"
      : "未读";
  return { status, following, pending: !exact || exact.action === "reset" };
}

export function useSignalJournal(owner?: string) {
  const key = owner ? "wealthos:signal-actions:" + owner : "";
  const [state, setState] = useState({ key: "", marks: [] as Mark[], failed: false });
  useEffect(() => {
    function restore() {
      try {
        const entries: Mark[] = JSON.parse((key && localStorage.getItem(key)) || "[]");
        const marks = entries
          .filter(
            (m) =>
              m &&
              (m.version == null || Number.isInteger(m.version)) &&
              [m.day, m.code, m.symbol, m.stage, m.batch, m.at].every((v) => typeof v === "string") &&
              ["read", "follow", "mute", "reset"].includes(m.action),
          )
          .slice(0, 1000);
        setState({ key, marks, failed: false });
      } catch {
        setState({ key, marks: [], failed: true });
      }
    }
    restore();
    const sync = (event: StorageEvent) => {
      if (!event.key || event.key === key) restore();
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [key]);
  const marks = state.key === key ? state.marks : [];
  function mark(event: Entry, action: Action) {
    if (!key || state.key !== key) return;
    const next = [
      { ...event, action, at: new Date().toISOString() },
      ...marks.filter((m) => eventKey(m) !== eventKey(event)),
    ].slice(0, 1000);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setState({ key, marks: next, failed: false });
    } catch {
      setState({ key, marks: next, failed: true });
    }
  }
  return { mark, marks, failed: state.failed, ready: state.key === key };
}
