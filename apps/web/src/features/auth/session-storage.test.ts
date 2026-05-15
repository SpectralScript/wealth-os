import { describe, expect, it } from "vitest";

import { clearStoredSession, readStoredSession, writeStoredSession } from "./session-storage";

class MemoryStorage implements Storage {
  private readonly values = new Map<string, string>();

  get length() {
    return this.values.size;
  }

  clear() {
    this.values.clear();
  }

  getItem(key: string) {
    return this.values.get(key) ?? null;
  }

  key(index: number) {
    return Array.from(this.values.keys())[index] ?? null;
  }

  removeItem(key: string) {
    this.values.delete(key);
  }

  setItem(key: string, value: string) {
    this.values.set(key, value);
  }
}

describe("会话存储", () => {
  it("存储并读取访问令牌和刷新令牌", () => {
    const storage = new MemoryStorage();

    writeStoredSession(
      {
        access_token: "access-token",
        refresh_token: "refresh-token",
      },
      storage,
    );

    expect(readStoredSession(storage)).toEqual({
      accessToken: "access-token",
      refreshToken: "refresh-token",
      refreshTokenHint: "sh-token",
    });
  });

  it("令牌不完整时返回 null 并清理存储", () => {
    const storage = new MemoryStorage();
    storage.setItem("wealthquant.access_token", "access-token");

    expect(readStoredSession(storage)).toBeNull();
    expect(storage.getItem("wealthquant.access_token")).toBeNull();
  });

  it("清理两个已存储令牌", () => {
    const storage = new MemoryStorage();
    storage.setItem("wealthquant.access_token", "access-token");
    storage.setItem("wealthquant.refresh_token", "refresh-token");

    clearStoredSession(storage);

    expect(storage.length).toBe(0);
  });
});
