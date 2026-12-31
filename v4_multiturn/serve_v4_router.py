"""Start independent vLLM OpenAI servers, one command per checkpoint.

    CUDA_VISIBLE_DEVICES=0 python serve_v4_router.py --mode pair --dry-run
    CUDA_VISIBLE_DEVICES=1 python serve_v4_router.py --mode eduardo

Use --mode qwen and --mode student separately on split hosts. Paths default to
models/<served-name>. Override each with --NAME-path. The
OpenAI client connects directly to each /v1 base URL. No forwarding proxy is
required. The older HF shim exposes different flags and drops EOC before
forming its HTTP response, so it cannot recover natural stopping here.

Qwen and Eduardo are Qwen3_5ForConditionalGeneration in the original model registry.
Use their native chat templates, text-only weights and the qwen3 parser.
For a compatible raw-tag backend use --reasoning-parser none. Verify both
thinking modes, the closing delimiter and EOC on real generations before use.
The client explicitly keeps special tokens and separates private output.
See https://docs.vllm.ai/en/latest/cli/serve/ and
https://docs.vllm.ai/en/v0.23.0/api/vllm/reasoning/qwen3_reasoning_parser/

Memory is a target per instance. On 80 GiB, 21% is 16.8 GiB, smaller than
~15 GiB of Llama BF16 weights plus 2 GiB for a single full 16K KV cache
(32 layers × 8 KV heads × 128 × 2 for K/V × 2 bytes × 16384). Use eager
execution and chunked prefill to limit peak allocations. Even the larger
student allocation below needs measurement on the actual GPU. Eight sequences
is a scheduling ceiling, not a guarantee of eight simultaneous 16K contexts.
Split the processes across hosts if capacity is insufficient.
"""
from __future__ import annotations

import argparse
import http.client
import ipaddress
import json
import os
import shlex
import signal
import subprocess
import sys
import time
from contextlib import suppress
from dataclasses import dataclass


MODELS = {
    "qwen": ("Qwen3.8-27B", 8000, 0.72),
    "student": ("Llama-3.1-8B-Instruct", 8001, 0.25),
    "eduardo": ("Eduardo-27b", 8002, 0.90),
}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["pair", *MODELS], default="pair")
    p.add_argument("--host", default="localhost")
    p.add_argument("--dry-run", "--print-commands", action="store_true")
    p.add_argument("--startup-timeout", type=float, default=900.0)
    p.add_argument("--max-model-len", type=int, default=16384)
    p.add_argument("--max-num-seqs", type=int, default=8)
    p.add_argument("--kv-cache-dtype", default="auto")
    p.add_argument("--reasoning-parser", default="qwen3")
    p.add_argument("--enforce-eager", action="store_true")
    p.add_argument("--gpu-memory-utilization", type=float, help="Override a single model's GPU share")
    for role, (name, port, _) in MODELS.items():
        p.add_argument(f"--{role}-path", default=f"models/{name}")
        p.add_argument(f"--{role}-port", type=int, default=port)
        p.add_argument(f"--{role}-gpu-memory-utilization", type=float)
    return p


@dataclass(frozen=True)
class Server:
    name: str
    port: int
    command: list[str]


def build_servers(args: argparse.Namespace) -> list[Server]:
    roles = ("qwen", "student") if args.mode == "pair" else (args.mode,)
    if args.mode == "pair" and args.gpu_memory_utilization is not None:
        raise ValueError("Use the separate --qwen- and --student-gpu-memory-utilization flags")
    if min(args.max_num_seqs, args.max_model_len, args.startup_timeout) <= 0:
        raise ValueError("Timeout and sequence limits must be positive")
    servers = []
    total = 0.0
    for role in roles:
        name, _, pair_memory = MODELS[role]
        port = getattr(args, f"{role}_port")
        fraction = getattr(args, f"{role}_gpu_memory_utilization")
        if args.gpu_memory_utilization is not None:
            if fraction is not None:
                raise ValueError("Specify only one GPU memory share for a single model")
            fraction = args.gpu_memory_utilization
        if fraction is None:
            fraction = pair_memory if args.mode == "pair" else 0.90
        total += fraction
        if not 0 < fraction <= 1 or total > 1:
            raise ValueError("Each model needs a positive GPU share and the total cannot exceed 1")
        if not 1 <= port <= 65535 or any(port == s.port for s in servers):
            raise ValueError("Use distinct valid server ports")
        command = [
            "vllm", "serve", getattr(args, f"{role}_path"), "--served-model-name", name,
            "--host", args.host, "--port", str(port), "--dtype", "bfloat16",
            "--max-model-len", str(args.max_model_len), "--max-num-seqs", str(args.max_num_seqs),
            "--gpu-memory-utilization", str(fraction), "--kv-cache-dtype", args.kv_cache_dtype,
            "--generation-config", "vllm", "--enable-chunked-prefill",
            "--max-num-batched-tokens", "2048",
        ]
        if args.enforce_eager:
            command.append("--enforce-eager")
        if role != "student":
            command += ["--language-model-only"]
            if args.reasoning_parser != "none":
                command += ["--reasoning-parser", args.reasoning_parser]
        servers.append(Server(name, port, command))
    return servers


def _ready(host: str, server: Server, context: int) -> bool:
    # Check the model alias too, so a healthy service on the wrong port fails.
    probe = host
    with suppress(ValueError):
        if ipaddress.ip_address(host).is_unspecified:
            probe = "localhost"
    conn = http.client.HTTPConnection(probe, server.port, timeout=3)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        response.read()
        if response.status != 200:
            return False
        conn.request("GET", "/v1/models")
        response = conn.getresponse()
        if response.status != 200:
            return False
        models = json.load(response)["data"]
        if not any(m.get("id") == server.name and m.get("max_model_len", context) == context
                   for m in models):
            raise RuntimeError(f"Unexpected model or context at port {server.port}")
        return True
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def _check_processes(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is not None:
            raise RuntimeError(f"{shlex.join(process.args)} exited with code {process.returncode}")


def _shutdown(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
    for process in processes:
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def main(argv=None) -> None:
    args = parser().parse_args(argv)
    servers = build_servers(args)
    for server in servers:
        print(shlex.join(server.command), flush=True)
    if args.mode == "pair":
        print("Check real GPU headroom. A single 16K Llama BF16 sequence needs "
              "about 17 GiB including weights, before runtime overhead.", file=sys.stderr)
    if args.dry_run:
        return
    processes: list[subprocess.Popen] = []
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        for server in servers:
            # Serial startup keeps one model's memory profiling stable while the
            # other is loading. Monitor both after startup and fail as a unit.
            processes.append(subprocess.Popen(server.command, start_new_session=True))
            deadline = time.monotonic() + args.startup_timeout
            while True:
                _check_processes(processes)
                if _ready(args.host, server, args.max_model_len):
                    print(f"Ready: {server.name} on port {server.port}", flush=True)
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"{server.name} did not become ready")
                time.sleep(2)
        while True:
            _check_processes(processes)
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown(processes)


if __name__ == "__main__":
    main()
