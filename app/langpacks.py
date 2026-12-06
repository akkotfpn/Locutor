"""Pacotes extras de idioma (japonês e chinês), instalados sob demanda pelo próprio app."""
import importlib.util
import logging
import subprocess
import sys
import threading
import time

import tasks
from engine import FAKE

log = logging.getLogger("locutor.langpacks")

PACKS = {
    # Não usamos "misaki[ja]": ele puxa o pyopenjtalk original, que não tem wheel para Windows
    # e exige compilador C++ (CMake/Visual Studio). O pyopenjtalk-plus fornece o mesmo módulo
    # "pyopenjtalk" com wheels prontas; o resto são as dependências do misaki[ja].
    # Dicionário: unidic-lite (~50 MB via PyPI) em vez do unidic completo, cujo download
    # (~770 MB de um servidor lento) levava horas.
    "ja": {"label": "japonês",
           "pip": ["--only-binary=pyopenjtalk-plus", "pyopenjtalk-plus",
                   "fugashi", "jaconv", "mojimoji", "unidic-lite"],
           "check": [("pyopenjtalk",), ("fugashi",), ("jaconv",), ("mojimoji",), ("unidic_lite",)],
           "post": []},
    "zh": {"label": "chinês", "pip": ["misaki[zh]"], "check": [("jieba",)], "post": []},
}

_fake_installed = set()


def installed(pack: str) -> bool:
    if FAKE:
        return pack in _fake_installed
    spec = PACKS.get(pack)
    if not spec:
        return True
    return all(any(importlib.util.find_spec(m) for m in group) for group in spec["check"])


def python_exe() -> str:
    return sys.executable.replace("pythonw.exe", "python.exe")


class Installer:
    def __init__(self):
        self.state = "idle"     # idle | running | done | error
        self.pack = None
        self.lines = []
        self._lock = threading.Lock()
        self.progress = tasks.Progress()

    def status(self) -> dict:
        return {"state": self.state, "pack": self.pack, "log": self.lines[-14:],
                "progress": self.progress.as_dict()}

    def _say(self, line: str):
        line = line.rstrip()
        if line:
            self.lines.append(line)
            self.lines = self.lines[-300:]
            log.info("[%s] %s", self.pack, line)

    def start(self, pack: str) -> bool:
        if pack not in PACKS:
            raise ValueError("pacote desconhecido")
        with self._lock:
            if self.state == "running":
                return False
            self.state, self.pack, self.lines = "running", pack, []
        threading.Thread(target=self._run, args=(pack,), daemon=True).start()
        return True

    def _cmd(self, args) -> int:
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # sem janela
        proc = subprocess.Popen([python_exe(), *args], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", creationflags=flags)
        for line in proc.stdout:
            self._say(line)
        return proc.wait()

    def _run(self, pack: str):
        spec = PACKS[pack]
        try:
            self._say(f"Instalando o suporte a {spec['label']}…")
            if FAKE:
                self.progress.reset("Baixando misaki (teste)")
                for i in range(20):
                    time.sleep(0.15)
                    self.progress.set((i + 1) * 5_000_000, 100_000_000)
                self.progress.reset("Instalando os arquivos")
                time.sleep(0.5)
                _fake_installed.add(pack)
            else:
                self.progress.reset("Preparando")
                code = tasks.run_pip(["install", *spec["pip"]], self._say, self.progress)
                if code != 0:
                    raise RuntimeError(f"o pip terminou com erro ({code})")
                for post in spec["post"]:
                    if importlib.util.find_spec(post[1]) is None:
                        continue
                    self._say("Baixando o dicionário do idioma (pode demorar)…")
                    self.progress.reset("Baixando o dicionário do idioma")
                    if self._cmd(post) != 0:
                        self._say("Aviso: o download do dicionário falhou; tentarei usar a versão leve.")
                importlib.invalidate_caches()
            self._say("Pronto! ✅")
            self.state = "done"
        except Exception as exc:  # noqa: BLE001
            self._say(f"Erro: {exc}")
            self.state = "error"
