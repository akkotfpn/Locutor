"""Ponto de entrada do Locutor: sobe o servidor local e abre a janela do app."""
import os
import sys
from pathlib import Path

# Com o pythonw não existe console: sys.stdout/sys.stderr viram None e bibliotecas como
# loguru e tqdm quebram ("Cannot log to objects of type 'NoneType'"). Mandamos tudo para um log.
HAS_CONSOLE = sys.stdout is not None and sys.stderr is not None
if not HAS_CONSOLE:
    _dir = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "Locutor"
    _dir.mkdir(parents=True, exist_ok=True)
    _sink = open(_dir / "console.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = sys.stdout or _sink
    sys.stderr = sys.stderr or _sink

import argparse
import json
import logging
import secrets
import shutil
import subprocess
import threading
import time
import urllib.request
import warnings
import webbrowser

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
warnings.filterwarnings("ignore")

import storage  # noqa: E402
from server import App, start_server  # noqa: E402

DATA = storage.data_dir()
INSTANCE = DATA / "instance.json"


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(DATA / "locutor.log", encoding="utf-8")]
        + ([logging.StreamHandler()] if HAS_CONSOLE else []),
    )


def running_instance():
    """Se já existe um Locutor aberto, devolve a URL dele."""
    try:
        info = json.loads(INSTANCE.read_text(encoding="utf-8"))
        url = f"http://127.0.0.1:{info['port']}"
        req = urllib.request.Request(url + "/api/state",
                                     headers={"X-Locutor-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=1.5):
            return f"{url}/?t={info['token']}"
    except Exception:  # noqa: BLE001
        return None


def find_browser():
    """Edge (sempre presente no Windows) ou Chrome, para abrir em modo janela de app."""
    candidates = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"),
                     os.environ.get("LOCALAPPDATA")):
            if not base:
                continue
            candidates += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                           Path(base) / "Google/Chrome/Application/chrome.exe"]
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            candidates.append(Path(p))
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def open_window(url: str):
    """Abre o app numa janela própria. Devolve o processo se der para acompanhar o fechamento."""
    browser = find_browser()
    if not browser:
        webbrowser.open(url)
        return None
    profile = DATA / "janela"
    args = [browser, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1240,860",
            "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
            "--autoplay-policy=no-user-gesture-required"]
    return subprocess.Popen(args)


def main():
    ap = argparse.ArgumentParser(description="Locutor")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-window", action="store_true", help="só o servidor (desenvolvimento)")
    args = ap.parse_args()

    setup_logging()
    log = logging.getLogger("locutor")

    existing = running_instance()
    if existing and not args.no_window:
        open_window(existing)
        return

    token = secrets.token_urlsafe(16)
    app = App(token)
    httpd = start_server(app, args.port)
    port = httpd.server_address[1]
    INSTANCE.write_text(json.dumps({"port": port, "token": token, "pid": os.getpid()}),
                        encoding="utf-8")
    url = f"http://127.0.0.1:{port}/?t={token}"
    log.info("Locutor rodando em %s", url)
    threading.Thread(target=app.warmup, daemon=True, name="warmup").start()

    if args.no_window:
        print(url, flush=True)
        while True:
            time.sleep(3600)

    proc = open_window(url)
    t0 = time.time()
    if proc is not None:
        proc.wait()
    # Se o navegador devolveu na hora (já estava aberto), acompanha pela "pulsação" da página.
    if proc is None or time.time() - t0 < 8:
        while True:
            time.sleep(5)
            beat = app.last_beat
            idle = time.time() - (beat or t0)
            if idle > (180 if beat else 300) and not app.jobs.busy():
                break
    else:
        while app.jobs.busy():  # termina o que estiver na fila antes de sair
            time.sleep(1)
    log.info("encerrando")
    try:
        INSTANCE.unlink()
    except OSError:
        pass
    httpd.shutdown()


if __name__ == "__main__":
    main()
