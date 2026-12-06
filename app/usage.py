"""Nome do processador/placa e uso de CPU e GPU (para os medidores no topo do app)."""
import re
import subprocess
import sys
import threading
import time

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
_cpu_name = None
_last = None
_lock = threading.Lock()


def _run(args, timeout=10) -> str:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def short_name(name: str) -> str:
    """'NVIDIA GeForce RTX 5070' -> 'RTX 5070'; 'AMD Ryzen 7 9800X3D 8-Core Processor' -> 'Ryzen 7 9800X3D'."""
    n = re.sub(r"\((R|TM|tm|r)\)", "", name or "")
    n = re.sub(r"\b\d+-Core\b|\b\d+th Gen\b|@\s*[\d.]+\s*GHz|with Radeon Graphics", "", n)
    n = re.sub(r"\b(NVIDIA|GeForce|AMD|Intel|Core|Processor|CPU)\b", "", n)
    n = re.sub(r"\s+", " ", n).strip(" -")
    return n or (name or "").strip()


def cpu_name() -> str:
    global _cpu_name
    if _cpu_name is None:
        name = ""
        if sys.platform.startswith("win"):
            name = _run(["powershell", "-NoProfile", "-Command",
                         "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"]).strip()
        else:
            try:
                for line in open("/proc/cpuinfo", encoding="utf-8"):
                    if line.startswith("model name"):
                        name = line.split(":", 1)[1].strip()
                        break
            except OSError:
                pass
        _cpu_name = name or "Processador"
    return _cpu_name


def _cpu_times():
    if sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes
        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel),
                                              ctypes.byref(user))
        f = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime  # noqa: E731
        i, k, u = f(idle), f(kernel), f(user)
        return i, k + u          # kernel já inclui o tempo ocioso
    with open("/proc/stat", encoding="utf-8") as fh:
        vals = [int(x) for x in fh.readline().split()[1:]]
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return idle, sum(vals)


def cpu_percent() -> float | None:
    global _last
    try:
        now = _cpu_times()
    except Exception:  # noqa: BLE001
        return None
    with _lock:
        prev, _last = _last, now
    if not prev:
        time.sleep(0.2)
        return cpu_percent()
    d_idle, d_total = now[0] - prev[0], now[1] - prev[1]
    return round(100 * (1 - d_idle / d_total), 1) if d_total > 0 else 0.0


def gpu_usage() -> dict | None:
    out = _run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits"], 5)
    if not out.strip():
        return None
    try:
        util, used, total = [float(x) for x in out.splitlines()[0].split(",")[:3]]
        return {"util": util, "mem_used": used, "mem_total": total}
    except ValueError:
        return None
