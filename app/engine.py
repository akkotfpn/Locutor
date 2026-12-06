"""Motor de voz: envolve o Kokoro-82M (síntese, mistura de vozes, tempos de cada palavra).

Com a variável de ambiente LOCUTOR_FAKE=1 o motor gera tons sintéticos no lugar da voz,
o que permite testar a interface sem instalar o PyTorch/Kokoro.
"""
import logging
import math
import os
import re
import threading
import time
import wave

import numpy as np

import voices

SR = 24000
REPO_ID = "hexgrad/Kokoro-82M"
FAKE = os.environ.get("LOCUTOR_FAKE") == "1"

log = logging.getLogger("locutor.engine")


class Cancelled(Exception):
    pass


class Engine:
    def __init__(self):
        self._lock = threading.RLock()
        self._model = None
        self._pipes = {}
        self.device = "cpu"
        self.state = "idle"        # idle | loading | ready | error
        self.message = ""

    # ------------------------------------------------------------------ carga
    def status(self) -> dict:
        return {"state": self.state, "device": self.device, "message": self.message,
                "fake": FAKE}

    def load(self):
        with self._lock:
            if self.state == "ready":
                return
            self.state = "loading"
            self.message = "Carregando o modelo de voz…"
            try:
                if FAKE:
                    time.sleep(0.5)
                else:
                    import torch
                    from kokoro import KModel
                    import storage
                    pref = storage.load_config().get("device", "auto")
                    self.device = "cuda" if pref != "cpu" and torch.cuda.is_available() else "cpu"
                    self._model = KModel(repo_id=REPO_ID).to(self.device).eval()
                self.state = "ready"
                self.message = ""
                log.info("modelo pronto (%s)", self.device)
            except Exception as exc:  # noqa: BLE001
                self.state = "error"
                self.message = f"Falha ao carregar o modelo: {exc}"
                log.exception("falha ao carregar o modelo")
                raise

    def reset(self):
        """Descarta o modelo carregado (para tentar de novo depois de um erro)."""
        with self._lock:
            self._model = None
            self._pipes = {}
            self.state = "idle"
            self.message = ""

    def _pipe(self, lang: str):
        if lang not in self._pipes:
            from kokoro import KPipeline
            try:
                self._pipes[lang] = KPipeline(lang_code=lang, repo_id=REPO_ID, model=self._model)
            except ImportError as exc:
                label = voices.LANGUAGES[lang]["label"]
                raise RuntimeError(f"Falta o pacote de idioma para {label}. "
                                   f"Instale pelo botão na lista de vozes. ({exc})") from exc
        return self._pipes[lang]

    def _voice_key(self, pipe, voice: str, mix_voice: str | None, weight: float) -> str:
        """Devolve a chave da voz no cache do pipeline, criando a mistura se for o caso."""
        if not mix_voice or mix_voice == voice or weight >= 0.999:
            return voice
        key = f"mix_{voice}_{mix_voice}_{int(round(weight * 100))}"
        if key not in pipe.voices:
            a = pipe.load_single_voice(voice)
            b = pipe.load_single_voice(mix_voice)
            pipe.voices[key] = a * weight + b * (1.0 - weight)
        return key

    # ---------------------------------------------------------------- síntese
    def synthesize(self, text: str, voice: str, *, mix_voice: str | None = None,
                   mix_weight: float = 1.0, speed: float = 1.0, pause_ms: int = 350,
                   replacements: list | None = None, normalize: bool = True,
                   progress=None, cancel: threading.Event | None = None):
        """Gera o áudio. Retorna (audio float32 mono 24 kHz, lista de palavras com tempos)."""
        if not voices.is_valid(voice):
            raise ValueError(f"Voz desconhecida: {voice}")
        if mix_voice and not voices.is_valid(mix_voice):
            raise ValueError(f"Voz desconhecida: {mix_voice}")
        extra = voices.LANGUAGES[voices.lang_of(voice)].get("extra")
        if extra:
            import langpacks
            if not langpacks.installed(extra):
                raise RuntimeError(f"A voz {voice} precisa do pacote de "
                                   f"{langpacks.PACKS[extra]['label']}. Clique em "
                                   "\"Instalar\" na lista de vozes.")
        text = apply_replacements(text, replacements or [])
        paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
        if not paragraphs:
            raise ValueError("O texto está vazio.")
        speed = float(min(max(speed, 0.5), 2.0))
        pause = np.zeros(int(SR * max(0, pause_ms) / 1000), dtype=np.float32)

        self.load()
        with self._lock:
            total = sum(len(p) for p in paragraphs)
            done = 0
            chunks, words = [], []
            offset = 0
            for i, para in enumerate(paragraphs):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                if i > 0 and len(pause):
                    chunks.append(pause)
                    offset += len(pause)
                if FAKE:
                    parts = _fake_tts(para, speed)
                else:
                    parts = self._kokoro_tts(para, voice, mix_voice, mix_weight, speed)
                for audio, toks in parts:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    base = offset / SR
                    for tok_text, ws, start, end in toks:
                        _add_word(words, tok_text, ws, base + start, base + end)
                    chunks.append(audio)
                    offset += len(audio)
                done += len(para)
                if progress:
                    progress(done / total)
            audio = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
        if normalize:
            peak = float(np.max(np.abs(audio))) or 1.0
            audio = audio * (0.89 / peak)  # pico em -1 dBFS
        return audio.astype(np.float32), words

    def _kokoro_tts(self, text, voice, mix_voice, mix_weight, speed):
        pipe = self._pipe(voices.lang_of(voice))
        key = self._voice_key(pipe, voice, mix_voice, mix_weight)
        for result in pipe(text, voice=key, speed=speed, split_pattern=None):
            audio = result.audio
            if audio is None:
                continue
            audio = audio.detach().cpu().numpy().astype(np.float32)
            toks = []
            for t in (result.tokens or []):
                if t.start_ts is None or t.end_ts is None:
                    continue
                toks.append((t.text, bool(t.whitespace), float(t.start_ts), float(t.end_ts)))
            yield audio, toks


# ------------------------------------------------------------------ utilidades
_PUNCT = re.compile(r"^[^\w]+$", re.UNICODE)


def _add_word(words, text, whitespace, start, end):
    text = text.strip()
    if not text:
        return
    if _PUNCT.match(text) and words:
        words[-1]["w"] += text
        words[-1]["e"] = max(words[-1]["e"], round(end, 3))
        return
    words.append({"w": text, "s": round(start, 3), "e": round(end, 3)})


def apply_replacements(text: str, entries: list) -> str:
    for e in entries:
        word, say = e.get("word", ""), e.get("say", "")
        if not word or not say:
            continue
        pattern = r"(?<!\w)" + re.escape(word) + r"(?!\w)"
        text = re.sub(pattern, say, text, flags=re.IGNORECASE)
    return text


def _fake_tts(text, speed):
    """Gera tons no lugar da voz (modo de teste)."""
    time.sleep(0.05 * len(text) / 40)
    out, toks, t = [], [], 0.0
    for w in text.split():
        dur = (0.08 + 0.055 * len(w)) / speed
        n = int(SR * dur)
        x = np.arange(n) / SR
        freq = 180 + 15 * (len(w) % 7)
        env = np.sin(np.pi * np.arange(n) / max(n, 1))
        out.append((0.3 * env * np.sin(2 * math.pi * freq * x)).astype(np.float32))
        toks.append((w, True, t, t + dur))
        gap = np.zeros(int(SR * 0.06 / speed), dtype=np.float32)
        out.append(gap)
        t += dur + len(gap) / SR
    yield (np.concatenate(out) if out else np.zeros(1, np.float32)), toks


def save_audio(path: str, audio: np.ndarray, fmt: str) -> str:
    """Salva em WAV ou MP3. Se o MP3 falhar, salva WAV e devolve o caminho real."""
    if fmt == "mp3":
        try:
            import soundfile as sf
            sf.write(path, audio, SR, format="MP3")
            return path
        except Exception:  # noqa: BLE001
            log.exception("falha ao salvar MP3, salvando WAV")
            path = os.path.splitext(path)[0] + ".wav"
    try:
        import soundfile as sf
        sf.write(path, audio, SR, subtype="PCM_16")
    except ImportError:
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
    return path


def wav_bytes(audio: np.ndarray) -> bytes:
    import io
    buf = io.BytesIO()
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(words: list, max_words: int = 7, max_chars: int = 42) -> str:
    """Agrupa as palavras em legendas curtas, quebrando em fim de frase e pausas longas."""
    cues, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        text = " ".join(x["w"] for x in cur)
        nxt = words[i + 1] if i + 1 < len(words) else None
        end_sentence = w["w"][-1:] in ".!?…"
        long_gap = nxt is not None and nxt["s"] - w["e"] > 0.6
        if (nxt is None or end_sentence or long_gap or len(cur) >= max_words
                or len(text) >= max_chars):
            cues.append((cur[0]["s"], cur[-1]["e"], text))
            cur = []
    lines = []
    for n, (s, e, t) in enumerate(cues, 1):
        lines += [str(n), f"{_ts(s)} --> {_ts(max(e, s + 0.3))}", t, ""]
    return "\n".join(lines)
