"""Catálogo de vozes do Kokoro-82M suportadas pelo Locutor.

O primeiro caractere do id indica o idioma (lang_code do Kokoro) e o segundo o gênero.
Japonês e chinês ficaram de fora porque exigem dependências extras do misaki.
"""

LANGUAGES = {
    "a": {"label": "Inglês (EUA)", "flag": "🇺🇸",
          "sample": "Hi! This is how I sound. Ready to narrate your next video?"},
    "b": {"label": "Inglês (Reino Unido)", "flag": "🇬🇧",
          "sample": "Hello! This is how I sound. Ready to narrate your next video?"},
    "p": {"label": "Português (Brasil)", "flag": "🇧🇷",
          "sample": "Olá! Essa é a minha voz. Pronto para narrar o seu próximo vídeo?"},
    "e": {"label": "Espanhol", "flag": "🇪🇸",
          "sample": "¡Hola! Así suena mi voz. ¿Listo para narrar tu próximo video?"},
    "f": {"label": "Francês", "flag": "🇫🇷",
          "sample": "Bonjour ! Voici ma voix. Prêt à raconter ta prochaine vidéo ?"},
    "i": {"label": "Italiano", "flag": "🇮🇹",
          "sample": "Ciao! Questa è la mia voce. Pronto a narrare il tuo prossimo video?"},
    "h": {"label": "Hindi", "flag": "🇮🇳",
          "sample": "नमस्ते! यह मेरी आवाज़ है। क्या आप अगला वीडियो शुरू करने के लिए तैयार हैं?"},
}

VOICE_IDS = [
    # Inglês americano
    "af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole",
    "af_nova", "af_river", "af_sarah", "af_sky",
    "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx",
    "am_puck", "am_santa",
    # Inglês britânico
    "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
    "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
    # Português do Brasil
    "pf_dora", "pm_alex", "pm_santa",
    # Espanhol
    "ef_dora", "em_alex", "em_santa",
    # Francês
    "ff_siwis",
    # Italiano
    "if_sara", "im_nicola",
    # Hindi
    "hf_alpha", "hf_beta", "hm_omega", "hm_psi",
]


def lang_of(voice_id: str) -> str:
    return voice_id[0]


def voice_info(voice_id: str) -> dict:
    lang = lang_of(voice_id)
    name = voice_id.split("_", 1)[1].capitalize()
    return {
        "id": voice_id,
        "name": name,
        "lang": lang,
        "lang_label": LANGUAGES[lang]["label"],
        "flag": LANGUAGES[lang]["flag"],
        "gender": "f" if voice_id[1] == "f" else "m",
    }


def all_voices() -> list:
    return [voice_info(v) for v in VOICE_IDS]


def is_valid(voice_id: str) -> bool:
    return voice_id in VOICE_IDS
