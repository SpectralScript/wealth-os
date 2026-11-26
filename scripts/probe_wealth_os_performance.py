#!/usr/bin/env python3
"""在本机独立开发服务上重复读取已授权的固定 S05 样本。"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import httpx


@dataclass(frozen=True)
class Case:
    method: str
    path: str
    body: dict | None = None


def cases(workload: dict) -> dict[str, Case]:
    return {
        "real_preview": Case(
            "POST",
            f"/data/versions/{UUID(workload['preview_reference'])}/preview",
            workload["preview_query"],
        ),
        "preview_2000": Case(
            "POST",
            f"/data/versions/{UUID(workload['boundary_reference'])}/preview",
            workload["boundary_query"],
        ),
        "factor_result": Case(
            "GET", f"/program-runs/{UUID(workload['factor_run'])}/result"
        ),
        "backtest_page": Case(
            "GET",
            f"/program-runs/{UUID(workload['backtest_run'])}/backtest-details"
            "?section=sessions&page=1&page_size=1",
        ),
    }


def measure(client: httpx.Client, case: Case, samples: int, concurrency: int) -> dict:
    def request(_: int) -> tuple[float, int, str]:
        start = time.perf_counter()
        response = client.request(case.method, case.path, json=case.body)
        elapsed = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        return (
            elapsed,
            len(response.content),
            hashlib.sha256(response.content).hexdigest(),
        )

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(request, range(samples)))
    times = sorted(timing for timing, _, _ in results)
    sizes = {size for _, size, _ in results}
    digests = {digest for _, _, digest in results}
    if len(digests) != 1 or len(sizes) != 1:
        raise ValueError(f"固定请求的响应内容发生变化：{case.path}")
    return {
        "samples": samples,
        "concurrency": concurrency,
        "p50_ms": round(times[math.ceil(samples * 0.5) - 1], 2),
        "p95_ms": round(times[math.ceil(samples * 0.95) - 1], 2),
        "max_ms": round(times[-1], 2),
        "response_bytes": sizes.pop(),
        "response_sha256": digests.pop(),
    }


def rss_bytes(pid: int) -> int:
    value = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True)
    return int(value.strip()) * 1024


def run(port: int, token: str, api_pid: int, workload: dict, samples: int) -> dict:
    cases_by_name = cases(workload)
    rss = [rss_bytes(api_pid)]
    errors: list[Exception] = []
    stop = threading.Event()

    def sample_rss() -> None:
        while not stop.wait(0.2):
            try:
                rss.append(rss_bytes(api_pid))
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                errors.append(error)
                return

    monitor = threading.Thread(target=sample_rss)
    monitor.start()
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}/api/v1",
            headers={"Authorization": f"Bearer {token}"},
            trust_env=False,
            timeout=30,
        ) as client:
            results = {}
            for name, case in cases_by_name.items():
                for _ in range(2):
                    client.request(
                        case.method, case.path, json=case.body
                    ).raise_for_status()
                serial = measure(client, case, samples, 1)
                concurrent = measure(client, case, samples, 4)
                if serial["response_sha256"] != concurrent["response_sha256"]:
                    raise ValueError(f"串行与并行结果不一致：{name}")
                results[name] = {"serial": serial, "parallel": concurrent}
    finally:
        stop.set()
        monitor.join()
    if errors:
        raise RuntimeError("无法完成 API 进程的 RSS 采样。") from errors[0]
    return {
        "warmup_per_case": 2,
        "rss_sampling_interval_ms": 200,
        "api_initial_rss_bytes": rss[0],
        "api_peak_sampled_rss_bytes": max(rss),
        "api_rss_samples": len(rss),
        "cases": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--api-pid", type=int, required=True)
    parser.add_argument("--workload", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.api_pid <= 1 or not 4 <= args.samples <= 40:
        parser.error("请使用有效的本机端口、API 进程号和 4 至 40 次采样。")
    token = os.environ.get("WEALTH_OS_PERF_TOKEN")
    if not token:
        parser.error("请提供本机验收账号的 WEALTH_OS_PERF_TOKEN。")
    workload = json.loads(args.workload.read_text())
    report = run(args.port, token, args.api_pid, workload, args.samples)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
