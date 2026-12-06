"""Servidor HTTP local (só 127.0.0.1) que liga a interface web ao motor de voz."""
import hashlib
import json
import logging
import mimetypes
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import engine as eng
import gpu
import langpacks
import storage
import voices

import updater
import usage

VERSION = updater.current_version()
WEB_DIR = Path(__file__).parent / "web"
log = logging.getLogger("locutor.server")


# ====================================================================== fila
class JobQueue:
    def __init__(self, engine: eng.Engine):
        self.engine = engine
        self.jobs = {}
        self.order = []
        self.q = queue.Queue()
        self.lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True, name="jobs").start()

    def submit(self, params: dict) -> dict:
        job = {
            "id": uuid.uuid4().hex[:10],
            "name": params.get("name") or "",
            "status": "queued",
            "progress": 0.0,
            "error": None,
            "result": None,
            "created": time.time(),
            "params": params,
            "_cancel": threading.Event(),
        }
        with self.lock:
            self.jobs[job["id"]] = job
            self.order.append(job["id"])
            self.order = self.order[-100:]
        self.q.put(job["id"])
        return self.public(job)

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job["status"] not in ("queued", "running"):
            return False
        job["_cancel"].set()
        if job["status"] == "queued":
            job["status"] = "cancelled"
        return True

    def busy(self) -> bool:
        return any(self.jobs[j]["status"] in ("queued", "running")
                   for j in self.order if j in self.jobs)

    @staticmethod
    def public(job: dict) -> dict:
        return {k: v for k, v in job.items() if not k.startswith("_") and k != "params"}

    def list(self) -> list:
        with self.lock:
            return [self.public(self.jobs[j]) for j in reversed(self.order) if j in self.jobs]

    def _worker(self):
        while True:
            job_id = self.q.get()
            job = self.jobs.get(job_id)
            if not job or job["status"] == "cancelled":
                continue
            job["status"] = "running"
            try:
                job["result"] = run_generation(self.engine, job["params"],
                                               lambda p: job.__setitem__("progress", p),
                                               job["_cancel"])
                job["progress"] = 1.0
                job["status"] = "done"
            except eng.Cancelled:
                job["status"] = "cancelled"
            except Exception as exc:  # noqa: BLE001
                log.exception("falha na geração")
                job["status"] = "error"
                job["error"] = str(exc)


def _safe_name(name: str) -> str:
    name = re.sub(r"[^\w\- ]+", "", name, flags=re.UNICODE).strip()
    name = re.sub(r"\s+", " ", name)
    return name[:60]


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suf = path.stem, path.suffix
    n = 2
    while (path.parent / f"{stem} ({n}){suf}").exists():
        n += 1
    return path.parent / f"{stem} ({n}){suf}"


def run_generation(engine: eng.Engine, p: dict, progress, cancel) -> dict:
    cfg = storage.load_config()
    text = str(p.get("text", "")).strip()
    voice = p.get("voice") or cfg["voice"]
    mix_voice = p.get("mix_voice") if p.get("mix_enabled") else None
    weight = float(p.get("mix_weight", 100)) / 100.0
    speed = float(p.get("speed", 1.0))
    fmt = "mp3" if p.get("format") == "mp3" else "wav"
    out_dir = Path(p.get("output_dir") or cfg["output_dir"]).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    audio, words = engine.synthesize(
        text, voice, mix_voice=mix_voice, mix_weight=weight, speed=speed,
        pause_ms=int(p.get("pause_ms", 350)), replacements=storage.load_dict(),
        normalize=bool(p.get("normalize", True)), progress=progress, cancel=cancel)

    base = _safe_name(p.get("name") or "") or _safe_name(" ".join(text.split()[:5])) or "narracao"
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M")
    path = _unique(out_dir / f"{base} - {stamp}.{fmt}")
    real = eng.save_audio(str(path), audio, fmt)
    srt_path = words_path = None
    if p.get("srt") and words:
        srt_path = str(Path(real).with_suffix(".srt"))
        Path(srt_path).write_text(eng.build_srt(words), encoding="utf-8")
    if p.get("words_json") and words:
        words_path = str(Path(real).with_suffix(".json"))
        Path(words_path).write_text(json.dumps(words, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    entry = storage.add_history({
        "name": Path(real).stem,
        "file": real,
        "srt": srt_path,
        "words": words_path,
        "text": text,
        "voice": voice,
        "mix_voice": mix_voice,
        "mix_weight": int(round(weight * 100)) if mix_voice else 100,
        "speed": speed,
        "format": Path(real).suffix[1:],
        "duration": round(len(audio) / eng.SR, 2),
        "has_timings": bool(words),
    })
    if words:  # tempos das palavras para a leitura sincronizada no app
        tdir = storage.data_dir() / "timings"
        tdir.mkdir(exist_ok=True)
        (tdir / f"{entry['id']}.json").write_text(json.dumps(words, ensure_ascii=False),
                                                  encoding="utf-8")
    return entry


# ==================================================================== prévias
def preview_audio(engine: eng.Engine, voice: str, text: str | None, mix_voice=None,
                  mix_weight=100, speed=1.0, use_cache=True) -> bytes:
    if not voices.is_valid(voice):
        raise ValueError("voz inválida")
    sample = text or voices.LANGUAGES[voices.lang_of(voice)]["sample"]
    key = hashlib.sha1(f"{voice}|{mix_voice}|{mix_weight}|{speed:.2f}|{sample}".encode()).hexdigest()[:16]
    cache = storage.data_dir() / "previews"
    cache.mkdir(exist_ok=True)
    f = cache / f"{voice}_{key}.wav"
    if use_cache and f.exists():
        return f.read_bytes()
    audio, _ = engine.synthesize(sample, voice, mix_voice=mix_voice,
                                 mix_weight=float(mix_weight) / 100.0, speed=speed,
                                 replacements=storage.load_dict() if text else [])
    data = eng.wav_bytes(audio)
    if use_cache:
        f.write_bytes(data)
    return data


# ==================================================================== sistema
def open_in_explorer(path: str):
    p = Path(path)
    if sys.platform.startswith("win"):
        import winfocus
        before = {h for h, _ in winfocus.explorer_windows()}
        folder = p.parent if p.is_file() else p
        if p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            os.startfile(str(p))  # noqa: S606
        threading.Thread(target=winfocus.focus_explorer, args=(folder.name, before),
                         daemon=True).start()
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(p)] if p.is_file() else ["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p if p.is_dir() else p.parent)])


_dialog_lock = threading.Lock()


def run_dialog(mode: str, **opts) -> str | None:
    """Abre uma caixa de diálogo nativa num processo separado e devolve o caminho escolhido."""
    exe = sys.executable.replace("pythonw.exe", "python.exe")
    args = [exe, str(Path(__file__).parent / "dialogs.py"), mode]
    for k, v in opts.items():
        if v:
            args += [f"--{k}", str(v)]
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # sem janela de console
    with _dialog_lock:
        try:
            out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                                 timeout=900, creationflags=flags)
        except Exception:  # noqa: BLE001
            log.exception("caixa de diálogo falhou")
            return None
    if out.returncode != 0:
        log.error("caixa de diálogo falhou: %s", out.stderr[-500:])
        raise RuntimeError("Não consegui abrir a janela de seleção (o Python está sem o tkinter?).")
    return out.stdout.strip() or None


def save_as(item_id: str) -> dict:
    item = storage.find_history(item_id)
    if not item or not item.get("file") or not os.path.exists(item["file"]):
        raise ValueError("Arquivo da narração não encontrado.")
    src = Path(item["file"])
    cfg = storage.load_config()
    chosen = run_dialog("save", initialdir=cfg.get("last_save_dir") or str(src.parent),
                        initialfile=src.name, ext=src.suffix, title="Salvar narração como")
    if not chosen:
        return {"cancelled": True, "entry": item}
    dest = Path(chosen)
    if dest.suffix.lower() != src.suffix.lower():
        dest = dest.with_name(dest.name + src.suffix) if not dest.suffix else dest.with_suffix(src.suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    updates = {}
    if dest.resolve() != src.resolve():
        shutil.move(str(src), str(dest))
        updates["file"] = str(dest)
        updates["name"] = dest.stem
        for key, suf in (("srt", ".srt"), ("words", ".json")):
            old = item.get(key)
            if old and os.path.exists(old):
                new = dest.with_suffix(suf)
                shutil.move(old, str(new))
                updates[key] = str(new)
    storage.save_config({"last_save_dir": str(dest.parent)})
    entry = storage.update_history(item_id, updates) if updates else item
    return {"cancelled": False, "entry": entry}


def active_tasks(app) -> list:
    """Tarefas longas para a faixa de progresso no topo do app."""
    out = []
    g = app.gpu.status()
    if g["state"] in ("running", "done", "error") and g["target"]:
        out.append({"id": "gpu", "state": g["state"],
                    "title": "Instalando motor da GPU" if g["target"] == "cuda" else "Instalando motor da CPU",
                    "done_title": "Motor da GPU pronto!" if g["target"] == "cuda" else "Motor da CPU pronto!",
                    "result": g["result"], **g["progress"]})
    i = app.installer.status()
    if i["state"] in ("running", "done", "error") and i["pack"]:
        label = langpacks.PACKS[i["pack"]]["label"]
        out.append({"id": f"lang-{i['pack']}", "state": i["state"],
                    "title": f"Instalando suporte a {label}", "done_title": f"Suporte a {label} instalado!",
                    "result": (i["log"] or [""])[-1], **i["progress"]})
    u = app.updater
    if u.state in ("running", "restart", "error"):
        out.append({"id": "update", "state": {"restart": "done"}.get(u.state, u.state),
                    "title": "Atualizando o Locutor", "done_title": "Atualização instalada!",
                    "result": u.message, **u.progress.as_dict()})
    e = app.engine
    if e.state == "loading" and not any(t["state"] == "running" for t in out):
        out.append({"id": "engine", "state": "running", "title": "Carregando o modelo de voz",
                    "done_title": "", "result": "", "stage": e.message, "percent": None,
                    "done": 0, "total": 0, "eta": None})
    return out


def lang_status(app) -> dict:
    return {"packs": {k: {"installed": langpacks.installed(k), "label": v["label"]}
                      for k, v in langpacks.PACKS.items()},
            "install": app.installer.status()}


def diagnostics(app) -> dict:
    from importlib import metadata
    info = {"python": sys.version.split()[0], "executable": sys.executable,
            "engine": app.engine.status(), "data_dir": str(storage.data_dir()),
            "version": VERSION}
    for pkg in ("kokoro", "misaki", "torch", "soundfile", "numpy"):
        try:
            info[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            info[pkg] = None
    if "torch" in sys.modules:
        torch = sys.modules["torch"]
        try:
            info["cuda"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        except Exception:  # noqa: BLE001
            info["cuda"] = None
    return info


def open_path(path: Path):
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])


# ================================================================= servidor
class App:
    def __init__(self, token: str):
        self.token = token
        self.engine = eng.Engine()
        self.jobs = JobQueue(self.engine)
        self.installer = langpacks.Installer()
        self.updater = updater.Updater()
        self.gpu = gpu.Setup(say=lambda line: logging.getLogger("locutor.gpu").info(line))
        self._gpu_info = None
        self.exit_event = threading.Event()
        self.last_beat = None
        self.started = time.time()

    def warmup(self):
        pending = storage.load_config().get("pending_gpu")
        if pending:
            with self.engine._lock:  # segura o motor até terminar a instalação
                self.engine.state = "loading"
                self.engine.message = ("Instalando o suporte à placa de vídeo…" if pending == "cuda"
                                       else "Instalando a versão para processador…")
                storage.save_config({"pending_gpu": None})
                self.gpu.target = pending
                self.gpu.state = "running"
                self.gpu.run(pending)
                if self.gpu.state != "done" and pending == "cuda":
                    storage.save_config({"device": "cpu"})
                self.engine.state = "idle"
                self.engine.message = ""
        try:
            self.engine.load()
        except Exception:  # noqa: BLE001
            pass


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"Locutor/{VERSION}"

        def log_message(self, fmt, *args):  # silencioso
            log.debug("%s - " + fmt, self.address_string(), *args)

        # ---- respostas
        def _send(self, code, body: bytes, ctype="application/json; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _err(self, msg, code=400):
            self._json({"error": msg}, code)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8"))

        def _authorized(self, qs) -> bool:
            tok = self.headers.get("X-Locutor-Token") or (qs.get("t") or [""])[0]
            return tok == app.token

        def _file(self, path: Path, ctype=None):
            if not path.is_file():
                return self._err("arquivo não encontrado", 404)
            ctype = ctype or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            size = path.stat().st_size
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                start = int(a or 0)
                end = int(b) if b else size - 1
                end = min(end, size - 1)
                with open(path, "rb") as f:
                    f.seek(start)
                    data = f.read(end - start + 1)
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            return self._send(200, path.read_bytes(), ctype, {"Accept-Ranges": "bytes"})

        # ---- rotas
        def do_GET(self):  # noqa: N802
            try:
                self._route("GET")
            except Exception as exc:  # noqa: BLE001
                log.exception("erro em GET %s", self.path)
                self._err(str(exc), 500)

        def do_POST(self):  # noqa: N802
            try:
                self._route("POST")
            except Exception as exc:  # noqa: BLE001
                log.exception("erro em POST %s", self.path)
                self._err(str(exc), 500)

        def _route(self, method):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            path = url.path

            if method == "GET" and not path.startswith(("/api/", "/media/")):
                name = "index.html" if path in ("/", "") else path.lstrip("/")
                target = (WEB_DIR / name).resolve()
                if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
                    return self._err("proibido", 403)
                return self._file(target)

            if not self._authorized(qs):
                return self._err("não autorizado", 401)

            if path.startswith("/media/"):
                item = storage.find_history(path.split("/")[2])
                if not item:
                    return self._err("não encontrado", 404)
                return self._file(Path(item["file"]))

            if method == "GET":
                if path == "/api/state":
                    return self._json({
                        "version": VERSION,
                        "engine": app.engine.status(),
                        "config": storage.load_config(),
                        "busy": app.jobs.busy(),
                    })
                if path == "/api/voices":
                    return self._json({"voices": voices.all_voices(),
                                       "languages": voices.LANGUAGES})
                if path == "/api/jobs":
                    return self._json({"jobs": app.jobs.list()})
                if path == "/api/history":
                    items = storage.load_history()
                    for h in items:
                        h["exists"] = bool(h.get("file")) and os.path.exists(h["file"])
                    return self._json({"items": items})
                if path == "/api/dict":
                    return self._json({"entries": storage.load_dict()})
                if path == "/api/update":
                    force = (qs.get("force") or ["0"])[0] == "1"
                    if not storage.load_config().get("check_updates", True) and not force:
                        return self._json({"current": VERSION, "available": False,
                                           "state": app.updater.state, "message": app.updater.message})
                    return self._json(app.updater.check(force))
                if path == "/api/gpu":
                    if app._gpu_info is None or (qs.get("refresh") or ["0"])[0] == "1":
                        app._gpu_info = gpu.detect()
                    tinfo = None
                    torch_mod = sys.modules.get("torch")
                    if torch_mod is not None and app.engine.state == "ready":
                        try:  # o torch pode estar no meio da importação em outra thread
                            tinfo = {"version": torch_mod.__version__,
                                     "cuda": torch_mod.version.cuda,
                                     "available": torch_mod.cuda.is_available()}
                        except AttributeError:
                            tinfo = None
                    return self._json({**app._gpu_info, "torch": tinfo,
                                       "device": app.engine.device,
                                       "pref": storage.load_config().get("device", "auto"),
                                       "setup": app.gpu.status()})
                if path == "/api/langs":
                    return self._json(lang_status(app))
                if path.startswith("/api/timings/"):
                    f = storage.data_dir() / "timings" / (path.split("/")[3].replace(".", "") + ".json")
                    words = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
                    return self._json({"words": words})
                if path == "/api/usage":
                    e = app.engine
                    return self._json({"cpu": usage.cpu_percent(), "cpu_name": usage.cpu_name(),
                                       "gpu": usage.gpu_usage() if e.device == "cuda" else None,
                                       "device": e.device,
                                       "device_name": e.device_name,
                                       "short": usage.short_name(e.device_name)})
                if path == "/api/tasks":
                    return self._json({"tasks": active_tasks(app)})
                if path == "/api/diag":
                    return self._json(diagnostics(app))
                if path == "/api/selftest.wav":
                    return self._file(storage.data_dir() / "previews" / "_selftest.wav", "audio/wav")
                if path.startswith("/api/preview/"):
                    voice = path.split("/")[3]
                    data = preview_audio(
                        app.engine, voice, None,
                        mix_voice=(qs.get("mix") or [None])[0],
                        mix_weight=int((qs.get("w") or [100])[0]),
                        speed=float((qs.get("speed") or [1.0])[0]))
                    return self._send(200, data, "audio/wav")
                return self._err("rota desconhecida", 404)

            body = self._body()
            if path == "/api/heartbeat":
                app.last_beat = time.time()
                return self._json({"ok": True})
            if path == "/api/config":
                return self._json({"config": storage.save_config(body)})
            if path == "/api/generate":
                if not str(body.get("text", "")).strip():
                    return self._err("Escreva o texto da narração primeiro.")
                return self._json({"job": app.jobs.submit(body)})
            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                return self._json({"ok": app.jobs.cancel(path.split("/")[3])})
            if path == "/api/speak":
                data = preview_audio(app.engine, body.get("voice", "bm_lewis"),
                                     str(body.get("text", ""))[:500] or None,
                                     mix_voice=body.get("mix_voice"),
                                     mix_weight=int(body.get("mix_weight", 100)),
                                     speed=float(body.get("speed", 1.0)), use_cache=False)
                return self._send(200, data, "audio/wav")
            if path == "/api/dict":
                return self._json({"entries": storage.save_dict(body.get("entries", []))})
            if path == "/api/install-lang":
                started = app.installer.start(body.get("pack", ""))
                return self._json({"started": started, **lang_status(app)})
            if path == "/api/update/apply":
                return self._json({"started": app.updater.apply()})
            if path == "/api/restart":
                if app.jobs.busy():
                    return self._err("Espere as narrações da fila terminarem antes de reiniciar.")
                flags = 0x00000008 | 0x00000200 if sys.platform.startswith("win") else 0
                subprocess.Popen(updater.restart_cmd(), creationflags=flags, close_fds=True)
                threading.Timer(0.4, app.exit_event.set).start()
                return self._json({"ok": True})
            if path == "/api/gpu/setup":
                target = "cuda" if body.get("target") == "cuda" else "cpu"
                storage.save_config({"device": "auto" if target == "cuda" else "cpu"})
                tm = sys.modules.get("torch")
                try:
                    cuda_ready = tm is not None and app.engine.state == "ready" and tm.cuda.is_available()
                except AttributeError:
                    cuda_ready = False
                if (target == "cpu" or cuda_ready) and not body.get("reinstall"):
                    # para só usar a CPU não precisa reinstalar nada: basta reiniciar o motor
                    app.engine.reset()
                    threading.Thread(target=app.warmup, daemon=True).start()
                    return self._json({"started": False, "switched": True})
                # o PyTorch em uso não pode ser trocado com o app aberto (os arquivos ficam travados
                # no Windows): a troca acontece logo depois de reiniciar, antes de carregar o motor.
                storage.save_config({"pending_gpu": target})
                return self._json({"restart": True})
            if path == "/api/engine/reload":
                app.engine.reset()
                threading.Thread(target=app.warmup, daemon=True).start()
                return self._json({"ok": True})
            if path == "/api/selftest":
                voice = body.get("voice") or storage.load_config()["voice"]
                sample = voices.LANGUAGES[voices.lang_of(voice)]["sample"] if voices.is_valid(voice) else ""
                t0 = time.time()
                try:
                    audio, _ = app.engine.synthesize(sample, voice)
                except Exception as exc:  # noqa: BLE001
                    log.exception("autoteste falhou")
                    return self._json({"ok": False, "error": str(exc)})
                took = time.time() - t0
                dur = len(audio) / eng.SR
                cache = storage.data_dir() / "previews"
                cache.mkdir(exist_ok=True)
                (cache / "_selftest.wav").write_bytes(eng.wav_bytes(audio))
                return self._json({"ok": True, "seconds": round(took, 2),
                                   "audio_seconds": round(dur, 2),
                                   "speed": round(dur / took, 1) if took else None,
                                   "device": app.engine.device})
            if path == "/api/shortcuts":
                import launcher_build
                ok = launcher_build.shortcuts() if sys.platform.startswith("win") else False
                return self._json({"ok": ok})
            if path == "/api/open-log":
                open_in_explorer(str(storage.data_dir() / "locutor.log"))
                return self._json({"ok": True})
            if path == "/api/history/delete":
                ok = storage.delete_history(body.get("id", ""), bool(body.get("delete_files")))
                return self._json({"ok": ok})
            if path == "/api/open":
                target = body.get("path")
                if body.get("id"):
                    item = storage.find_history(body["id"])
                    target = item and item.get("file")
                if not target:
                    target = storage.load_config()["output_dir"]
                    Path(target).mkdir(parents=True, exist_ok=True)
                open_in_explorer(target)
                return self._json({"ok": True})
            if path == "/api/pick-folder":
                cfg = storage.load_config()
                folder = run_dialog("folder", initialdir=body.get("initial") or cfg["output_dir"],
                                    title=body.get("title") or "Escolher pasta")
                if folder and body.get("remember", True):
                    storage.save_config({"output_dir": folder})
                return self._json({"folder": folder})
            if path == "/api/save-as":
                return self._json(save_as(body.get("id", "")))
            return self._err("rota desconhecida", 404)

    return Handler


def start_server(app: App, port: int = 0) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    return httpd
