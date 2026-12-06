"""Atualização automática a partir do GitHub (baixa o ZIP do branch main e copia por cima)."""
import io
import json
import logging
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

import tasks
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "akkotfpn/Locutor"
VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/main/VERSION"
# A API do GitHub não fica presa no cache de ~5 min do raw.githubusercontent.com
API_URL = f"https://api.github.com/repos/{REPO}/contents/VERSION?ref=main"
ZIP_URL = f"https://codeload.github.com/{REPO}/zip/refs/heads/main"
SKIP = {".venv", ".git"}

log = logging.getLogger("locutor.updater")


def current_version() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


def _vtuple(v: str):
    out = []
    for part in v.strip().split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def _get(url: str, timeout=10, accept=None) -> bytes:
    headers = {"User-Agent": "Locutor-updater", "Cache-Control": "no-cache"}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return r.read()


class Updater:
    def __init__(self):
        self.state = "idle"        # idle | running | restart | error
        self.message = ""
        self.latest = None
        self._checked = 0
        self.progress = tasks.Progress()

    def check(self, force=False) -> dict:
        if force or time.time() - self._checked > 300:
            for url, accept in ((API_URL, "application/vnd.github.raw"),
                                (VERSION_URL + f"?t={int(time.time())}", None)):
                try:
                    self.latest = _get(url, 5, accept).decode().strip()
                    break
                except Exception as exc:  # noqa: BLE001
                    log.info("não consegui checar atualização em %s: %s", url, exc)
            self._checked = time.time()
        cur = current_version()
        return {"current": cur, "latest": self.latest,
                "available": bool(self.latest) and _vtuple(self.latest) > _vtuple(cur),
                "state": self.state, "message": self.message, "progress": self.progress.as_dict()}

    def apply(self) -> bool:
        if self.state == "running":
            return False
        self.state, self.message = "running", "Baixando a versão nova…"
        threading.Thread(target=self._run, daemon=True, name="update").start()
        return True

    def _run(self):
        try:
            old_req = (ROOT / "requirements.txt").read_bytes() if (ROOT / "requirements.txt").exists() else b""
            self.progress.reset("Baixando a versão nova")
            req = urllib.request.Request(ZIP_URL, headers={"User-Agent": "Locutor-updater"})
            chunks = []
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    buf = r.read(65536)
                    if not buf:
                        break
                    chunks.append(buf)
                    done += len(buf)
                    self.progress.set(done, total)
            data = b"".join(chunks)
            self.progress.reset("Instalando os arquivos")
            self.message = "Instalando os arquivos…"
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = z.namelist()
                top = names[0].split("/")[0] + "/"
                for name in names:
                    rel = name[len(top):]
                    if not rel or name.endswith("/"):
                        continue
                    if rel.split("/")[0] in SKIP:
                        continue
                    dest = (ROOT / rel).resolve()
                    if ROOT not in dest.parents:
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    content = z.read(name)
                    if rel.endswith((".bat", ".ps1")) and b"\r\n" not in content:
                        content = content.replace(b"\n", b"\r\n")
                    dest.write_bytes(content)
            new_req = (ROOT / "requirements.txt").read_bytes()
            if new_req != old_req:
                self.message = "Atualizando dependências…"
                exe = sys.executable.replace("pythonw.exe", "python.exe")
                flags = 0x08000000 if sys.platform.startswith("win") else 0
                subprocess.run([exe, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt"),
                                "--disable-pip-version-check", "-q"], check=True,
                               creationflags=flags)
            self.state = "restart"
            self.message = f"Versão {current_version()} instalada. Reinicie para usar."
            log.info("atualizado para %s", current_version())
        except Exception as exc:  # noqa: BLE001
            log.exception("falha na atualização")
            self.state = "error"
            self.message = f"Não deu para atualizar: {exc}"


def restart_cmd() -> list:
    exe = sys.executable
    return [exe, str(ROOT / "app" / "main.py"), "--attach"]


def info_json() -> str:
    return json.dumps({"version": current_version()})
