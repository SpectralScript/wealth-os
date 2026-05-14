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

describe("session storage", () => {
  it("stores and reads an access and refresh token pair", () => {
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

  it("returns null and clears storage when a token pair is incomplete", () => {
    const storage = new MemoryStorage();
    storage.setItem("wealthquant.access_token", "access-token");

    expect(readStoredSession(storage)).toBeNull();
    expect(storage.getItem("wealthquant.access_token")).toBeNull();
  });

  it("clears both stored tokens", () => {
    const storage = new MemoryStorage();
    storage.setItem("wealthquant.access_token", "access-token");
    storage.setItem("wealthquant.refresh_token", "refresh-token");

    clearStoredSession(storage);

    expect(storage.length).toBe(0);
  });
});
