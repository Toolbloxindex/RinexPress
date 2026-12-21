"""Sample Windows CPU and memory load while the single locked Linux schedule runs."""

import argparse
import os
import subprocess
import sys
import time

import psutil
from dispatch_plan import CACHE
from flow_plan import ROOT, archive, formatted, require


def sample():
    # Windows total and logical-processor activity. No process enumeration.
    utilization = psutil.cpu_percent(percpu=True)
    return {
        "utc_ns": time.time_ns(),
        "logical_cpu_percent": utilization,
        "free_bytes": psutil.virtual_memory().available,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fr", required=True)
    parser.add_argument("--au", required=True)
    parser.add_argument("--fx", required=True)
    args = parser.parse_args()
    require(sys.platform == "win32" and os.name == "nt", "Windows monitor")
    require(
        not (CACHE / "start.json").exists() and not (CACHE / "windows.json").exists(),
        "Previously initiated measurement",
    )
    command = [
        "wsl.exe",
        "-d",
        "Ubuntu",
        "--exec",
        "python3",
        "-u",
        "tools/dispatch.py",
        "run",
        "--fr",
        args.fr,
        "--au",
        args.au,
        "--fx",
        args.fx,
    ]
    start = time.time_ns()
    sample()
    readings = []
    with subprocess.Popen(command, cwd=ROOT) as job:
        while job.poll() is None:
            try:
                job.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            readings.append(sample())
        code = job.returncode
    result = {
        "start_ns": start,
        "end_ns": time.time_ns(),
        "sampling_s": 2,
        "psutil": psutil.__version__,
        "returncode": code,
        "readings": readings,
    }
    archive(CACHE / "windows.json", formatted(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
