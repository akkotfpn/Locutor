"""Progresso de tarefas longas (pip, downloads) para mostrar porcentagem na interface."""
import re
import subprocess
import sys
import time

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
_RAW = re.compile(r"^Progress (\d+) of (\d+)")
_DL = re.compile(r"Downloading (\S+?)(?:-\d[\w.+%-]*)?(?:\.whl|\.tar\.gz)?(?:\.metadata)? \(([\d.]+) ([kMG]B)\)")
_pip_raw_ok = None


def python_exe() -> str:
    return sys.executable.replace("pythonw.exe", "python.exe")


class Progress:
    def __init__(self):
        self.reset()

    def reset(self, stage: str = ""):
        self.stage = stage
        self.done = 0
        self.total = 0
        self.t0 = time.time()

    def set(self, done: int, total: int):
        if total and total != self.total:
            self.t0 = time.time()
        self.done, self.total = done, total

    def as_dict(self) -> dict:
        pct = self.done / self.total if self.total else None
        eta = None
        if pct and 0.02 < pct < 1:
            el = time.time() - self.t0
            eta = el * (1 - pct) / pct
        return {"stage": self.stage, "percent": pct, "done": self.done, "total": self.total,
                "eta": eta}


def pip_supports_raw() -> bool:
    global _pip_raw_ok
    if _pip_raw_ok is None:
        try:
            out = subprocess.run([python_exe(), "-m", "pip", "--version"], capture_output=True,
                                 text=True, timeout=30, creationflags=NO_WINDOW).stdout
            ver = tuple(int(x) for x in re.search(r"pip (\d+)\.(\d+)", out).groups())
            _pip_raw_ok = ver >= (24, 1)
        except Exception:  # noqa: BLE001
            _pip_raw_ok = False
    return _pip_raw_ok


def run_pip(args, say, progress: Progress) -> int:
    """Roda o pip mostrando o progresso do download (quando o pip suporta --progress-bar raw)."""
    global _pip_raw_ok
    raw = pip_supports_raw()
    cmd = [python_exe(), "-m", "pip", *args, "--disable-pip-version-check"]
    if raw:
        cmd += ["--progress-bar", "raw"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    bad_option = False
    for line in proc.stdout:
        m = _RAW.match(line.strip())
        if m:
            progress.set(int(m.group(1)), int(m.group(2)))
            continue
        if "━" in line:  # barra de progresso visual
            continue
        if "progress-bar" in line and "invalid choice" in line:
            bad_option = True
        d = _DL.search(line)
        if d and "metadata" not in line:
            progress.reset(f"Baixando {d.group(1)}")
        elif line.startswith("Installing collected packages"):
            progress.reset("Instalando os arquivos")
        say(line)
    code = proc.wait()
    if code != 0 and bad_option:
        _pip_raw_ok = False
        return run_pip(args, say, progress)
    return code
