"""Sample the training computer's health for the web monitor.

Every 10 seconds it records CPU use, memory use, GPU use, GPU memory, GPU temperature and power
(nvidia-smi), and, when a sensor source is available, CPU temperature and fan speeds. It keeps
the last 30 minutes in records-local/health.json, which publish_live.py copies to the `live`
branch (monitor/index.json), and it publishes that branch every 2 minutes so the remote monitor
stays fresh between the training loop's own publishes.

CPU temperature and fan RPM are not exposed by Windows itself. Run LibreHardwareMonitor
(https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) with "Remote web server" on
(Options > Remote Web Server > Run, port 8085) and they appear automatically. Without it those
values stay empty and the monitor says so.

    pythonw scripts/health_sampler.py             # run in the background (Windows)
    python  scripts/health_sampler.py --once      # print one sample and exit
    python  scripts/health_sampler.py --no-publish

Only numbers are written: no host name, user name or path.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulator"))
OUT = ROOT / "records-local" / "health.json"
INTERVAL = 10
KEEP = 30 * 60 // INTERVAL
NO_WINDOW = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}

try:
    import psutil
except ImportError:  # the monitor shows CPU and memory as unavailable
    psutil = None


def nvidia():
    fields = ["utilization.gpu", "memory.used", "memory.total", "temperature.gpu", "power.draw", "fan.speed",
              "clocks.gr"]
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, **NO_WINDOW).stdout.strip().splitlines()[0]
    except (OSError, IndexError, subprocess.SubprocessError):
        return {}
    values = []
    for value in out.split(","):
        try:
            values.append(float(value))
        except ValueError:
            values.append(None)
    used, total = values[1], values[2]
    return {"gpu": values[0], "gpu_mem": round(100 * used / total, 1) if used is not None and total else None,
            "gpu_mem_gb": round(used / 1024, 2) if used is not None else None, "gpu_temp": values[3],
            "gpu_watts": values[4], "gpu_fan": values[5], "gpu_clock": values[6]}


def libre_hardware_monitor():
    """CPU package temperature and fan RPMs from LibreHardwareMonitor's web server, if running."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8085/data.json", timeout=2) as response:
            tree = json.load(response)
    except (OSError, ValueError):
        return {}
    temps, fans = [], []

    def walk(node, path):
        text = node.get("Text", "")
        value = str(node.get("Value", "")).replace(",", ".").split(" ")[0]
        try:
            number = float(value)
        except ValueError:
            number = None
        if number is not None and "°C" in str(node.get("Value", "")) and any("cpu" in p.lower() or "intel" in p.lower()
                                                                           for p in path):
            temps.append((text, number))
        if number is not None and "RPM" in str(node.get("Value", "")):
            fans.append(number)
        for child in node.get("Children", []):
            walk(child, path + [text])

    walk(tree, [])
    package = [t for name, t in temps if "package" in name.lower()]
    cpu_temp = package[0] if package else (max(t for _, t in temps) if temps else None)
    fans = [f for f in fans if f > 0]
    return {"cpu_temp": cpu_temp, "fans": fans[:3] or None}


def sample():
    row = {"t": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if psutil:
        memory = psutil.virtual_memory()
        row.update(cpu=psutil.cpu_percent(interval=None), mem=memory.percent,
                   mem_gb=round(memory.used / 2 ** 30, 1), mem_total_gb=round(memory.total / 2 ** 30, 1))
        if hasattr(psutil, "sensors_temperatures") and "cpu_temp" not in row:
            try:
                temps = psutil.sensors_temperatures() or {}
                core = temps.get("coretemp") or temps.get("k10temp") or []
                if core:
                    row["cpu_temp"] = max(t.current for t in core)
            except (OSError, AttributeError):
                pass
    row.update(nvidia())
    row.update({k: v for k, v in libre_hardware_monitor().items() if v is not None})
    return {k: v for k, v in row.items() if v is not None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--no-publish", action="store_true")
    args = parser.parse_args()
    if psutil:
        psutil.cpu_percent(interval=None)  # first call primes the counter
        time.sleep(1)
    if args.once:
        print(json.dumps(sample(), indent=1))
        return
    try:
        history = json.loads(OUT.read_text(encoding="utf-8")).get("samples", [])
    except (OSError, ValueError, AttributeError):
        history = []
    last_publish = 0.0
    while True:
        history = (history + [sample()])[-KEEP:]
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps({"interval_sec": INTERVAL, "samples": history}, separators=(",", ":")),
                       encoding="utf-8")
        os.replace(tmp, OUT)
        if not args.no_publish and time.monotonic() - last_publish > 120:
            last_publish = time.monotonic()
            try:
                import publish_live
                publish_live.publish(min_interval=110)
            except Exception:  # never let publishing stop sampling
                pass
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
