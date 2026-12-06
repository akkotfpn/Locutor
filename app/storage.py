"""Configurações, histórico e dicionário de pronúncia (arquivos JSON na pasta de dados)."""
import json
import os
import threading
import time
import uuid
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    d = Path(base) / "Locutor"
    d.mkdir(parents=True, exist_ok=True)
    return d


APP_ROOT = Path(__file__).resolve().parent.parent


def default_output_dir() -> str:
    return str(Path.home() / "Downloads" / "Narrações Locutor")


DEFAULT_CONFIG = {
    "voice": "bm_lewis",
    "mix_enabled": False,
    "mix_voice": "am_michael",
    "mix_weight": 70,          # % da voz principal
    "speed": 1.0,
    "pause_ms": 350,           # pausa entre parágrafos
    "format": "wav",           # wav | mp3
    "srt": True,               # gerar legenda .srt
    "words_json": False,       # gerar .json com o tempo de cada palavra
    "normalize": True,
    "output_dir": default_output_dir(),
    "favorites": ["bm_lewis", "am_michael"],
    "lang_filter": "all",
    "lang_voices": {"a": "am_michael", "b": "bm_lewis", "p": "pf_dora", "e": "ef_dora",
                    "f": "ff_siwis", "i": "if_sara", "h": "hf_alpha", "j": "jf_alpha",
                    "z": "zf_xiaoxiao"},
    "check_updates": True,
    "device": "auto",          # auto | cpu  (auto usa a placa NVIDIA se o PyTorch com CUDA estiver instalado)
    "pending_gpu": None,       # troca de CPU/GPU agendada para o próximo início
    "presets": [{"name": "Narrador (Lewis)", "voice": "bm_lewis", "speed": 1.0, "pause_ms": 350,
                 "mix_enabled": False, "mix_voice": "am_michael", "mix_weight": 70}],
    "ui_zoom": 100,
    "show_meters": True,
    "ask_save": True,          # perguntar onde salvar quando a narração termina
    "last_save_dir": "",
}

DEFAULT_DICT = [
    {"word": "btop", "say": "bee top"},
    {"word": "SQL", "say": "sequel"},
]

_lock = threading.Lock()


def _read(path: Path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path: Path, value):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ---------- token da interface ----------
def app_token() -> str:
    """Token fixo por instalação: a janela continua válida depois de reiniciar o app."""
    import secrets
    path = data_dir() / "token.txt"
    try:
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) >= 16:
            return tok
    except OSError:
        pass
    tok = secrets.token_urlsafe(18)
    path.write_text(tok, encoding="utf-8")
    return tok


# ---------- configuração ----------
def load_config() -> dict:
    with _lock:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(_read(data_dir() / "config.json", {}))
        # não misturar as narrações com os arquivos do próprio app
        try:
            if Path(cfg["output_dir"]).resolve() == APP_ROOT:
                cfg["output_dir"] = default_output_dir()
                _write(data_dir() / "config.json", cfg)
        except OSError:
            pass
        return cfg


def save_config(update: dict) -> dict:
    with _lock:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(_read(data_dir() / "config.json", {}))
        for k, v in update.items():
            if k in DEFAULT_CONFIG:
                cfg[k] = v
        _write(data_dir() / "config.json", cfg)
        return cfg


# ---------- dicionário de pronúncia ----------
def load_dict() -> list:
    with _lock:
        path = data_dir() / "dict.json"
        if not path.exists():
            _write(path, DEFAULT_DICT)
        return _read(path, list(DEFAULT_DICT))


def save_dict(entries: list) -> list:
    clean = []
    for e in entries:
        w = str(e.get("word", "")).strip()
        s = str(e.get("say", "")).strip()
        if w and s:
            clean.append({"word": w, "say": s})
    with _lock:
        _write(data_dir() / "dict.json", clean)
    return clean


# ---------- histórico ----------
MAX_HISTORY = 300


def load_history() -> list:
    with _lock:
        items = _read(data_dir() / "history.json", [])
    return [h for h in items if isinstance(h, dict)]


def add_history(entry: dict) -> dict:
    entry = dict(entry)
    entry.setdefault("id", uuid.uuid4().hex[:12])
    entry.setdefault("created", time.time())
    with _lock:
        items = _read(data_dir() / "history.json", [])
        items.insert(0, entry)
        for old in items[MAX_HISTORY:]:  # não deixa sobrar arquivo de tempos de itens antigos
            try:
                os.remove(data_dir() / "timings" / f"{old.get('id')}.json")
            except OSError:
                pass
        _write(data_dir() / "history.json", items[:MAX_HISTORY])
    return entry


def find_history(item_id: str):
    for h in load_history():
        if h.get("id") == item_id:
            return h
    return None


def update_history(item_id: str, fields: dict):
    with _lock:
        items = _read(data_dir() / "history.json", [])
        found = None
        for h in items:
            if h.get("id") == item_id:
                h.update(fields)
                found = h
                break
        _write(data_dir() / "history.json", items)
    return found


def delete_history(item_id: str, delete_files: bool = False) -> bool:
    with _lock:
        items = _read(data_dir() / "history.json", [])
        keep, removed = [], None
        for h in items:
            if h.get("id") == item_id and removed is None:
                removed = h
            else:
                keep.append(h)
        _write(data_dir() / "history.json", keep)
    if removed:
        try:
            os.remove(data_dir() / "timings" / f"{item_id}.json")
        except OSError:
            pass
    if removed and delete_files:
        for key in ("file", "srt", "words"):
            p = removed.get(key)
            if p:
                try:
                    os.remove(p)
                except OSError:
                    pass
    return removed is not None
