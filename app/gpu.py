"""Escolha entre processador (CPU) e placa de vídeo NVIDIA (CUDA) para o motor de voz.

Uso pelo instalador:   python gpu.py ask        (pergunta no console e instala o PyTorch certo)
Uso pelo app:          Setup().start("cuda"|"cpu") em segundo plano, com log.
"""
import importlib.util
import re
import subprocess
import sys
import threading

TORCH_INDEX = "https://download.pytorch.org/whl/{}"
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
VERIFY = ("import torch; assert torch.cuda.is_available(), 'CUDA indisponível'; "
          "x = torch.randn(256, 256, device='cuda'); (x @ x).sum().item(); "
          "print(torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0))")


def python_exe() -> str:
    return sys.executable.replace("pythonw.exe", "python.exe")


def _run(args, timeout=20) -> str:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def detect() -> dict:
    """Placas de vídeo instaladas e, se houver NVIDIA, o que o driver suporta."""
    names = []
    if sys.platform.startswith("win"):
        out = _run(["powershell", "-NoProfile", "-Command",
                    "(Get-CimInstance Win32_VideoController).Name"])
        names = [n.strip() for n in out.splitlines() if n.strip()]
    nvidia = None
    smi = _run(["nvidia-smi", "--query-gpu=name,compute_cap,driver_version",
                "--format=csv,noheader"])
    if smi.strip():
        parts = [p.strip() for p in smi.splitlines()[0].split(",")]
        head = _run(["nvidia-smi"])
        m = re.search(r"CUDA\s+(?:UMD\s+)?Version\s*:\s*([\d.]+)", head)
        try:
            cc = float(parts[1])
        except (IndexError, ValueError):
            cc = 0.0
        driver = parts[2] if len(parts) > 2 else ""
        drv_cuda = 0.0
        if m:
            try:
                drv_cuda = float(".".join(m.group(1).split(".")[:2]))
            except ValueError:
                drv_cuda = 0.0
        if not drv_cuda:
            drv_cuda = cuda_from_driver(driver)
        nvidia = {"name": parts[0], "compute_cap": cc, "driver": driver, "driver_cuda": drv_cuda}
    low = " ".join(names).lower()
    return {
        "gpus": names,
        "nvidia": nvidia,
        "amd": "radeon" in low,
        "intel_arc": "arc" in low and "intel" in low,
    }


def cuda_from_driver(driver: str) -> float:
    """Versão máxima de CUDA suportada pelo número do driver (quando o nvidia-smi não informa)."""
    try:
        major = int(driver.split(".")[0])
    except (ValueError, IndexError):
        return 0.0
    for min_driver, cuda in ((580, 13.0), (570, 12.8), (560, 12.6), (550, 12.4), (525, 12.0)):
        if major >= min_driver:
            return cuda
    return 0.0


def cuda_plan(nv: dict) -> list:
    """Ordem de pacotes CUDA a tentar, conforme a placa e o driver."""
    drv = nv.get("driver_cuda", 0.0)
    cc = nv.get("compute_cap", 0.0)
    plan = []
    if drv >= 13.0 and cc >= 7.5:      # CUDA 13 exige driver novo e placa Turing (RTX 20) ou mais nova
        plan.append("cu130")
    if drv >= 13.2 and cc >= 7.5:
        plan.append("cu132")
    if drv >= 12.8:
        plan.append("cu128")            # inclui as RTX 50 (Blackwell)
    if drv >= 12.6 and cc < 12.0:
        plan.append("cu126")
    return plan


def torch_info() -> dict:
    out = _run([python_exe(), "-c",
                "import torch, json; print(json.dumps({'version': torch.__version__, "
                "'cuda': torch.version.cuda, 'available': torch.cuda.is_available()}))"], 60)
    try:
        import json
        return json.loads(out.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {"version": None, "cuda": None, "available": False}


class Setup:
    """Instala o PyTorch para CPU ou CUDA em segundo plano, guardando o log."""

    def __init__(self, say=None):
        self.state = "idle"     # idle | running | done | error
        self.target = None
        self.lines = []
        self.result = ""
        self._say_ext = say

    def status(self) -> dict:
        return {"state": self.state, "target": self.target, "log": self.lines[-14:],
                "result": self.result}

    def say(self, line: str):
        line = line.rstrip()
        if not line:
            return
        self.lines = (self.lines + [line])[-300:]
        if self._say_ext:
            self._say_ext(line)

    def _pip(self, *args) -> int:
        proc = subprocess.Popen([python_exe(), "-m", "pip", *args, "--disable-pip-version-check"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        for line in proc.stdout:
            if "%" not in line or "━" not in line:  # sem as barras de progresso
                self.say(line)
        return proc.wait()

    def _install_torch(self, index: str) -> bool:
        have = importlib.util.find_spec("torch") is not None
        extra = ["--force-reinstall", "--no-deps"] if have else []
        self.say(f"Baixando o PyTorch ({index})… pode demorar, são alguns GB.")
        return self._pip("install", "torch", "--index-url", TORCH_INDEX.format(index), *extra) == 0

    def _verify(self) -> str | None:
        out = _run([python_exe(), "-c", VERIFY], 180)
        return out.strip() or None

    def start(self, target: str) -> bool:
        if self.state == "running":
            return False
        self.state, self.target, self.lines, self.result = "running", target, [], ""
        threading.Thread(target=self.run, args=(target,), daemon=True).start()
        return True

    def run(self, target: str) -> bool:
        try:
            if target == "cuda":
                info = detect()
                nv = info["nvidia"]
                if not nv:
                    raise RuntimeError("Nenhuma placa NVIDIA encontrada (o nvidia-smi não respondeu).")
                self.say(f"Placa: {nv['name']} · driver {nv['driver']} (CUDA até {nv['driver_cuda']})")
                plan = cuda_plan(nv)
                if not plan:
                    raise RuntimeError("O driver da NVIDIA é antigo demais. Atualize o driver "
                                       "(GeForce Experience / site da NVIDIA) e tente de novo.")
                for idx in plan:
                    if not self._install_torch(idx):
                        self.say(f"Pacote {idx} indisponível, tentando o próximo…")
                        continue
                    ok = self._verify()
                    if ok:
                        self.result = f"GPU ativa: {ok}"
                        self.say(f"✅ {self.result}")
                        self.state = "done"
                        return True
                    self.say(f"O pacote {idx} instalou, mas a placa não respondeu. Tentando outro…")
                self.say("Não deu para ativar a placa de vídeo. Voltando para o processador…")
                self._install_torch("cpu")
                raise RuntimeError("A placa de vídeo não funcionou com o motor de voz; "
                                   "o Locutor continua usando o processador.")
            self.say("Instalando a versão para processador (CPU)…")
            if not self._install_torch("cpu"):
                raise RuntimeError("o pip terminou com erro")
            self.result = "Usando o processador (CPU)."
            self.say(f"✅ {self.result}")
            self.state = "done"
            return True
        except Exception as exc:  # noqa: BLE001
            self.say(f"Erro: {exc}")
            self.result = str(exc)
            self.state = "error"
            return False


def ask():
    """Pergunta interativa usada pelo Locutor.bat na primeira instalação."""
    info = detect()
    nv = info["nvidia"]
    print()
    print("  Placas de vídeo encontradas:", ", ".join(info["gpus"]) or "nenhuma")
    print()
    if not nv:
        if info["amd"]:
            print("  Aviso: placas AMD Radeon ainda não são suportadas pelo motor de voz no Windows.")
            print("  O Locutor vai usar o processador (CPU) — o modelo é leve e gera mais rápido")
            print("  do que o tempo real mesmo assim.")
        else:
            print("  Nenhuma placa NVIDIA encontrada: o Locutor vai usar o processador (CPU).")
        return
    print("  Como você quer rodar o Locutor?")
    print("    [1] Processador (CPU)  - funciona em qualquer PC, download menor")
    print(f"    [2] Placa de vídeo NVIDIA ({nv['name']})  - mais rápido, download de ~3 GB")
    choice = ""
    while choice not in ("1", "2"):
        choice = input("  Digite 1 ou 2 e aperte Enter: ").strip()
    if choice == "2":
        s = Setup(say=lambda line: print("   ", line, flush=True))
        s.run("cuda")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ask":
        try:
            ask()
        except KeyboardInterrupt:
            pass
