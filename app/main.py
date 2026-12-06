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
# cache maior para os kernels da GPU compilados na hora (placas novas, ex.: RTX 50)
os.environ.setdefault("CUDA_CACHE_MAXSIZE", str(4 * 1024 ** 3))
os.environ.setdefault("CUDA_MODULE_LOADING", "LAZY")
warnings.filterwarnings("ignore")

import storage  # noqa: E402
from server import App, start_server  # noqa: E402

DATA = storage.data_dir()
INSTANCE = DATA / "instance.json"
PREFERRED_PORT = 47811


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
    first = not profile.exists()
    args = [browser, f"--app={url}", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
            "--autoplay-policy=no-user-gesture-required"]
    if first:  # depois o navegador lembra o tamanho e a posição que você deixou
        args.append("--window-size=1280,880")
    return subprocess.Popen(args)


def bind_server(app, preferred: int, attempts: int):
    """Tenta a porta fixa (para a janela sobreviver a reinícios) e cai para uma livre."""
    for i in range(attempts):
        try:
            return start_server(app, preferred)
        except OSError:
            time.sleep(0.5)
    return start_server(app, 0)


def main():
    ap = argparse.ArgumentParser(description="Locutor")
    ap.add_argument("--port", type=int, default=PREFERRED_PORT)
    ap.add_argument("--no-window", action="store_true", help="só o servidor (desenvolvimento)")
    ap.add_argument("--attach", action="store_true",
                    help="reinício: não abre janela nova, a janela atual recarrega sozinha")
    args = ap.parse_args()

    setup_logging()
    log = logging.getLogger("locutor")

    if args.attach:
        time.sleep(1.5)  # espera a instância anterior liberar a porta
    else:
        existing = running_instance()
        if existing and not args.no_window:
            open_window(existing)
            return

    app = App(storage.app_token())
    httpd = bind_server(app, args.port, 20 if args.attach else 1)
    port = httpd.server_address[1]
    INSTANCE.write_text(json.dumps({"port": port, "token": app.token, "pid": os.getpid()}),
                        encoding="utf-8")
    url = f"http://127.0.0.1:{port}/?t={app.token}"
    log.info("Locutor rodando em %s", url)
    threading.Thread(target=app.warmup, daemon=True, name="warmup").start()
    import launcher_build
    threading.Thread(target=launcher_build.ensure, daemon=True, name="exe").start()

    if args.no_window:
        print(url, flush=True)
        app.exit_event.wait()
    else:
        proc = None if args.attach else open_window(url)
        t0 = time.time()
        while not app.exit_event.wait(1):
            if proc is not None and proc.poll() is not None:
                if time.time() - t0 < 8:
                    proc = None  # o navegador entregou a janela a outro processo: usa a pulsação
                elif not app.jobs.busy():
                    break        # janela fechada
                continue
            if proc is None:
                beat = app.last_beat
                idle = time.time() - (beat or t0)
                if idle > (180 if beat else 300) and not app.jobs.busy():
                    break
    log.info("encerrando")
    try:
        info = json.loads(INSTANCE.read_text(encoding="utf-8"))
        if info.get("pid") == os.getpid():
            INSTANCE.unlink()
    except (OSError, ValueError):
        pass
    httpd.shutdown()


if __name__ == "__main__":
    main()
