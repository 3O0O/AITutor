#!/usr/bin/env python3
"""Log observations for CUDA logical device zero. Retry discovery and sampling failures."""
import argparse
from collections import deque
import ctypes
import json
import subprocess
import sys
import time

import common_vllm as common


class _Memory(ctypes.Structure):
    _fields_ = [(k, ctypes.c_ulonglong) for k in ("total", "free", "used")]


def _native_mig_memory(device):
    """Use the driver-provided NVML library when the Python bindings are absent."""
    lib = ctypes.CDLL("libnvidia-ml.so.1")

    def check(code):
        if code:
            raise RuntimeError(f"NVML error {code}")

    handle, memory = ctypes.c_void_p(), _Memory()
    check(lib.nvmlInit_v2())
    try:
        check(lib.nvmlDeviceGetHandleByUUID(device.encode("ascii"), ctypes.byref(handle)))
        check(lib.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(memory)))
        return memory.used // 2**20, None
    finally:
        lib.nvmlShutdown()


def _mig_sample(device):
    try:
        import pynvml as nv
    except (ImportError, OSError):
        return _native_mig_memory(device)
    nv.nvmlInit()
    try:
        handle = nv.nvmlDeviceGetHandleByUUID(device)
        used = nv.nvmlDeviceGetMemoryInfo(handle).used // 2**20
        try:
            util = nv.nvmlDeviceGetUtilizationRates(handle).gpu
        except (nv.NVMLError, AttributeError):
            util = None
        return used, util
    finally:
        nv.nvmlShutdown()


def _smi(device):
    mig = device.startswith("MIG-")
    fields = ("uuid," if mig else "") + "memory.used,utilization.gpu"
    result = subprocess.check_output(
        ["nvidia-smi", "-i", device, "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
        timeout=10, text=True, stderr=subprocess.STDOUT)
    values = [s.strip() for s in result.strip().split(",")]
    # Some driver versions can only report physical GPU metrics. Do not assign
    # those to an instance even if the query itself appeared to succeed.
    if mig and values.pop(0).lower() != device.lower():
        raise ValueError("MIG query did not return the requested instance UUID")
    mem, util = values
    return int(mem), int(util) if util.isdigit() else None


def sample(device):
    if device.startswith("GPU-"):
        return _smi(device)
    if not device.startswith("MIG-"):
        raise ValueError("logical device UUID required")
    try:
        return _mig_sample(device)
    except Exception as nv_error:
        try:
            return _smi(device)
        except Exception as cli_error:
            raise RuntimeError(f"NVML unavailable ({nv_error}), UUID query failed ({cli_error})") from cli_error


def observations():
    recent = deque()
    device = None
    while True:
        row = {"unix_time": time.time(), "uuid": None}
        try:
            if device is None:
                device = common.cuda_device_info()
            uid = device["gpu_uuid"]
            row.update(uuid=uid, gpu_name=device["gpu_name"], is_mig=device["is_mig"],
                       gpu_total_bytes=device["gpu_total_bytes"])
            mem, util = sample(uid)
            row.update(memory_mib=mem, utilization_pct=util)
            if util is not None:
                now = time.monotonic()
                recent.append((now, util))
                while recent[0][0] < now - 1800:
                    recent.popleft()
                mean = sum(u for _, u in recent) / len(recent)
                row.update(rolling_30min_pct=mean, samples=len(recent),
                           below_long_job_target=not device["is_mig"] and (mem < 24576 or mean <= 50))
            else:
                row["utilization_unavailable"] = True
        except Exception as exc:
            row["unavailable"] = f"{type(exc).__name__}: {exc}"
            device = None
            recent.clear()
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mig", action="store_true", help="legacy hint, actual device takes precedence")
    parser.parse_args()
    last_error = None
    for row in observations():
        error = row.get("unavailable")
        if error and error != last_error:
            print(f"WARNING GPU telemetry unavailable, retrying in 20s ({error})", file=sys.stderr, flush=True)
        last_error = error
        print(json.dumps(row), flush=True)
        time.sleep(20)


if __name__ == "__main__":
    main()
