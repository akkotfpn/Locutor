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
from collections import OrderedDict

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
        self._cache = OrderedDict()   # trechos já narrados: regerar com pequenas edições é instantâneo
        self._cache_samples = 0
        self.device = "cpu"
        self.device_name = ""
        self.state = "idle"        # idle | loading | ready | error
        self.message = ""

    # ------------------------------------------------------------------ carga
    def status(self) -> dict:
        import usage
        return {"state": self.state, "device": self.device, "message": self.message,
                "device_name": self.device_name, "short_name": usage.short_name(self.device_name),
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
                    import usage
                    self.device_name = usage.cpu_name()
                else:
                    import torch
                    from kokoro import KModel
                    import storage
                    cfg = storage.load_config()
                    pref = cfg.get("device", "auto")
                    self.device = "cuda" if pref != "cpu" and torch.cuda.is_available() else "cpu"
                    if self.device == "cuda":
                        # NÃO usar cudnn.benchmark: o tamanho de cada frase muda e ele
                        # re-testaria os algoritmos a cada frase nova (deixava a GPU lenta)
                        torch.backends.cudnn.benchmark = False
                    else:
                        torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
                    cfg_path, model_path = _local("config.json"), _local("kokoro-v1_0.pth")
                    if cfg_path and model_path:  # já baixado: não consulta a internet
                        self._model = KModel(repo_id=REPO_ID, config=cfg_path, model=model_path)
                    else:
                        self._model = KModel(repo_id=REPO_ID)
                    self._model = self._model.to(self.device).eval()
                if self.device == "cuda":
                    import torch
                    self.device_name = torch.cuda.get_device_name(0)
                else:
                    import usage
                    self.device_name = usage.cpu_name()
                if not FAKE:
                    self._warm(cfg.get("voice", "am_michael"))
                self.state = "ready"
                self.message = ""
                log.info("modelo pronto (%s · %s)", self.device, self.device_name)
            except Exception as exc:  # noqa: BLE001
                self.state = "error"
                self.message = f"Falha ao carregar o modelo: {exc}"
                log.exception("falha ao carregar o modelo")
                raise

    def _warm(self, voice: str):
        """Primeira inferência 'de aquecimento': carrega os kernels da GPU, o G2P do idioma
        e a voz, para a primeira narração de verdade já sair rápida."""
        t0 = time.time()
        self.message = "Aquecendo o motor…"
        try:
            for v in dict.fromkeys([voice, "am_michael"]):
                if not voices.is_valid(v) or voices.LANGUAGES[voices.lang_of(v)].get("extra"):
                    continue
                sample = voices.LANGUAGES[voices.lang_of(v)]["sample"]
                for _ in self._kokoro_tts(sample, v, None, 1.0, 1.0):
                    pass
            log.info("aquecimento em %.1fs", time.time() - t0)
        except Exception:  # noqa: BLE001
            log.exception("aquecimento falhou (seguindo assim mesmo)")

    def reset(self):
        """Descarta o modelo carregado (para tentar de novo depois de um erro)."""
        with self._lock:
            self._model = None
            self._pipes = {}
            self._cache.clear()
            self._cache_samples = 0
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

    def _ensure_voice(self, pipe, voice: str):
        """Carrega a voz do cache local (sem ida à internet); baixa só se ainda não tiver."""
        if voice in pipe.voices:
            return
        path = _local(f"voices/{voice}.pt")
        if path:
            import torch
            pipe.voices[voice] = torch.load(path, weights_only=True)
        else:
            pipe.voices[voice] = pipe.load_single_voice(voice)

    def _voice_key(self, pipe, voice: str, mix_voice: str | None, weight: float) -> str:
        """Devolve a chave da voz no cache do pipeline, criando a mistura se for o caso."""
        self._ensure_voice(pipe, voice)
        if mix_voice:
            self._ensure_voice(pipe, mix_voice)
        if not mix_voice or mix_voice == voice or weight >= 0.999:
            return voice
        key = f"mix_{voice}_{mix_voice}_{int(round(weight * 100))}"
        if key not in pipe.voices:
            pipe.voices[key] = pipe.voices[voice] * weight + pipe.voices[mix_voice] * (1.0 - weight)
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
        seq = build_sequence(text, pause_ms)
        if not any(kind == "text" for kind, _ in seq):
            raise ValueError("O texto está vazio.")
        speed = float(min(max(speed, 0.5), 2.0))

        self.load()
        with self._lock:
            t_start = time.time()
            total = sum(len(v) for k, v in seq if k == "text") or 1
            done = 0
            chunks, words = [], []
            offset = 0
            for kind, value in seq:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                if kind == "pause":
                    n = int(SR * value)
                    if n and chunks:
                        chunks.append(np.zeros(n, dtype=np.float32))
                        offset += n
                    continue
                if FAKE:
                    parts = _fake_tts(value, speed)
                else:
                    parts = self._kokoro_tts(value, voice, mix_voice, mix_weight, speed)
                for audio, toks in parts:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    base = offset / SR
                    for tok_text, ws, start, end in toks:
                        _add_word(words, tok_text, ws, base + start, base + end)
                    chunks.append(audio)
                    offset += len(audio)
                done += len(value)
                if progress:
                    progress(done / total)
            audio = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
            took = time.time() - t_start
            log.info("síntese: %d caracteres, %.1fs de áudio em %.2fs (%.1fx tempo real, %s)",
                     total, len(audio) / SR, took, (len(audio) / SR) / took if took else 0, self.device)
        if normalize:
            audio = normalize_loudness(audio)
        return audio.astype(np.float32), words

    CACHE_MAX_SAMPLES = SR * 60 * 15  # ~15 min de áudio em memória

    def _kokoro_tts(self, text, voice, mix_voice, mix_weight, speed):
        ck = (voice, mix_voice if mix_voice and mix_voice != voice and mix_weight < 0.999 else None,
              round(mix_weight, 2), round(speed, 3), text)
        hit = self._cache.get(ck)
        if hit is not None:
            self._cache.move_to_end(ck)
            log.info("trecho reaproveitado do cache (%d caracteres)", len(text))
            yield from hit
            return
        parts = []
        t0 = time.time()
        for part in self._kokoro_tts_raw(text, voice, mix_voice, mix_weight, speed):
            parts.append(part)
            yield part
        log.info("trecho: %d caracteres em %.2fs", len(text), time.time() - t0)
        self._cache[ck] = parts
        self._cache_samples += sum(len(a) for a, _ in parts)
        while self._cache_samples > self.CACHE_MAX_SAMPLES and len(self._cache) > 1:
            _, old = self._cache.popitem(last=False)
            self._cache_samples -= sum(len(a) for a, _ in old)

    def _kokoro_tts_raw(self, text, voice, mix_voice, mix_weight, speed):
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


def normalize_loudness(audio: np.ndarray, target_db: float = -18.0, ceiling: float = 0.94):
    """Volume padronizado para vídeo: RMS da fala em ~-18 dBFS (perto de -16 LUFS, bom
    para Shorts/Reels) com um limitador suave para os picos não estourarem."""
    if audio.size == 0:
        return audio
    frame = int(SR * 0.05)
    n = len(audio) // frame
    if n == 0:
        peak = float(np.max(np.abs(audio))) or 1.0
        return audio * (ceiling / peak)
    frames = audio[: n * frame].reshape(n, frame)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    voiced = rms[rms > 10 ** (-50 / 20)]
    if voiced.size == 0:
        return audio
    level = float(np.sqrt(np.mean(voiced ** 2)))
    gain = min((10 ** (target_db / 20)) / level, 10.0)
    y = audio * gain
    knee = ceiling * 0.8
    over = np.abs(y) > knee
    if over.any():  # limitador suave: comprime só o que passa do joelho
        mag = np.abs(y[over])
        y[over] = np.sign(y[over]) * (knee + (ceiling - knee) * np.tanh((mag - knee) / (ceiling - knee)))
    return y.astype(np.float32)


def _local(filename: str):
    """Caminho do arquivo no cache do Hugging Face, sem acessar a internet (ou None)."""
    try:
        from huggingface_hub import hf_hub_download
        return hf_hub_download(REPO_ID, filename, local_files_only=True)
    except Exception:  # noqa: BLE001
        return None


def _add_word(words, text, whitespace, start, end):
    text = text.strip()
    if not text:
        return
    if _PUNCT.match(text) and words:
        words[-1]["w"] += text
        words[-1]["e"] = max(words[-1]["e"], round(end, 3))
        return
    words.append({"w": text, "s": round(start, 3), "e": round(end, 3)})


PAUSE_RE = re.compile(r"\[\s*(?:pausa|pause)(?:\s+([\d.,]+)\s*s?)?\s*\]", re.IGNORECASE)
DEFAULT_MARK_PAUSE = 0.8


def build_sequence(text: str, pause_ms: int) -> list:
    """Divide o texto em trechos e pausas: parágrafos ganham a pausa padrão e
    marcadores como [pausa] ou [pausa 1.5s] ganham a pausa pedida."""
    seq = []
    pos = 0
    pieces = []
    for m in PAUSE_RE.finditer(text):
        pieces.append(("text", text[pos:m.start()]))
        secs = DEFAULT_MARK_PAUSE
        if m.group(1):
            try:
                secs = float(m.group(1).replace(",", "."))
            except ValueError:
                pass
        pieces.append(("mark", min(max(secs, 0.0), 10.0)))
        pos = m.end()
    pieces.append(("text", text[pos:]))
    para_pause = max(0, pause_ms) / 1000
    for kind, value in pieces:
        if kind == "mark":
            seq.append(("pause", value))
            continue
        paras = [p.strip() for p in re.split(r"\n+", value) if p.strip()]
        for i, para in enumerate(paras):
            if i > 0 and para_pause:
                seq.append(("pause", para_pause))
            seq.append(("text", para))
    # junta pausas seguidas (fica a maior) e tira pausas do começo e do fim
    out = []
    for kind, value in seq:
        if kind == "pause" and out and out[-1][0] == "pause":
            out[-1] = ("pause", max(out[-1][1], value))
        else:
            out.append((kind, value))
    while out and out[0][0] == "pause":
        out.pop(0)
    while out and out[-1][0] == "pause":
        out.pop()
    return out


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
