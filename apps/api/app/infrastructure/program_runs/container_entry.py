"""容器内 PID 1 监督器；Worker 消失后仍按期限退出，容器退出回收所有后代。"""

from __future__ import annotations

import json
import os
import resource
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path


def supervise() -> dict[str, object] | None:
    payload = sys.stdin.buffer.read(4 * 1048576)
    limits = json.loads(payload)["environment"]["isolation"]
    for name in ("work", "logs", "artifacts"):
        Path("/candidate/storage", name).mkdir(exist_ok=True)
    os.chdir("/candidate/storage/work")
    resource.setrlimit(resource.RLIMIT_CPU, (limits["cpu_seconds"], limits["cpu_seconds"] + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits["output_bytes"], limits["output_bytes"]))
    command = [
        sys.executable,
        "-I",
        "-B",
        str(Path(__file__).with_name("child.py")),
        "/wealth-quant",
    ]
    child = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    assert child.stdin is not None and child.stdout is not None
    os.set_blocking(child.stdin.fileno(), False)
    os.set_blocking(child.stdout.fileno(), False)
    output = bytearray()
    offset = 0
    deadline = time.monotonic() + limits["wall_seconds"]
    with selectors.DefaultSelector() as selector:
        selector.register(child.stdin, selectors.EVENT_WRITE)
        selector.register(child.stdout, selectors.EVENT_READ)
        while selector.get_map():
            if time.monotonic() >= deadline:
                return {"error": "execution_timeout"}
            for key, _ in selector.select(0.1):
                if key.fileobj is child.stdin:
                    try:
                        offset += os.write(child.stdin.fileno(), payload[offset:])
                    except BrokenPipeError:
                        offset = len(payload)
                    if offset == len(payload):
                        selector.unregister(child.stdin)
                        child.stdin.close()
                else:
                    chunk = os.read(child.stdout.fileno(), 8192)
                    if not chunk:
                        selector.unregister(child.stdout)
                        continue
                    output.extend(chunk)
                    if len(output) > limits["output_bytes"]:
                        return {"error": "output_limit"}
    remaining = deadline - time.monotonic()
    try:
        code = child.wait(timeout=max(0.01, remaining))
    except subprocess.TimeoutExpired:
        return {"error": "execution_timeout"}
    if code != 0:
        return {"error": "resource_limit" if code in (-9, -24, -25) else "execution_failed"}
    sys.stdout.buffer.write(output)
    sys.stdout.buffer.flush()
    return None


if __name__ == "__main__":

    def deadline(signum: int, frame: object) -> None:
        raise TimeoutError("宿主输入或监督器超时。")

    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(65)
    try:
        response = supervise()
    except Exception:
        response = {"error": "execution_failed"}
    if response:
        print(json.dumps(response), flush=True)
    # PID 1 退出后由容器运行时回收残留后代，不依赖已失联的宿主 Worker。
