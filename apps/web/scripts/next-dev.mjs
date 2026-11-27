#!/usr/bin/env node

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const webDir = resolve(scriptDir, "..");
const repoRoot = resolve(webDir, "../..");
const nextCli = resolve(repoRoot, "node_modules/next/dist/bin/next");
const webProjectArg = relative(repoRoot, webDir).split(sep).join("/");

if (!existsSync(nextCli)) {
  console.error("未找到 Next.js CLI，请先在仓库根目录安装依赖。");
  process.exit(1);
}

process.chdir(repoRoot);

const child = spawn(
  process.execPath,
  [nextCli, "dev", webProjectArg, ...process.argv.slice(2)],
  {
    env: {
      ...process.env,
      INIT_CWD: repoRoot,
      PWD: repoRoot,
      WATCHPACK_POLLING: process.env.WATCHPACK_POLLING ?? "false",
    },
    stdio: "inherit",
  },
);

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    if (!child.killed) {
      child.kill(signal);
    }
  });
}

child.on("error", (error) => {
  console.error(`启动前端开发服务失败：${error.message}`);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.exit(0);
  }

  process.exit(code ?? 0);
});
