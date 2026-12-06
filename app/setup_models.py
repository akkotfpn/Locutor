"""Baixa o modelo e os dados de idioma na instalação, para o app abrir pronto."""
import os
import sys
import warnings

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
warnings.filterwarnings("ignore")


def main():
    print("\n[Locutor] Baixando o modelo de voz (~330 MB, só na primeira vez)...", flush=True)
    from kokoro import KPipeline
    for lang, voice, text in (("a", "am_michael", "Hello."), ("b", "bm_lewis", "Hello.")):
        pipe = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
        for _ in pipe(text, voice=voice):
            pass
    print("[Locutor] Modelo pronto!", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"[Locutor] Aviso: não deu para baixar o modelo agora ({exc}).")
        print("[Locutor] Ele será baixado na primeira vez que você gerar uma narração.")
        sys.exit(0)
