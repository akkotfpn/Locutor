"""Caixas de diálogo nativas (Salvar como / Escolher pasta), sempre na frente da janela do app.

Rodam num processo separado: python dialogs.py save|folder [opções] -> imprime o caminho escolhido.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["save", "folder"])
    ap.add_argument("--initialdir", default="")
    ap.add_argument("--initialfile", default="")
    ap.add_argument("--ext", default=".wav")
    ap.add_argument("--title", default="")
    a = ap.parse_args()

    import tkinter as tk
    from tkinter import filedialog

    import winfocus

    root = tk.Tk()
    root.title("Locutor")
    root.attributes("-alpha", 0.0)
    root.geometry("1x1+200+200")
    root.attributes("-topmost", True)
    root.update()
    try:
        winfocus.force_foreground(int(root.wm_frame(), 16))
    except Exception:  # noqa: BLE001
        pass
    root.focus_force()
    initialdir = a.initialdir if a.initialdir and os.path.isdir(a.initialdir) else os.path.expanduser("~")
    if a.mode == "save":
        kinds = {".wav": ("Áudio WAV", "*.wav"), ".mp3": ("Áudio MP3", "*.mp3")}
        path = filedialog.asksaveasfilename(
            parent=root, title=a.title or "Salvar narração", initialdir=initialdir,
            initialfile=a.initialfile, defaultextension=a.ext,
            filetypes=[kinds.get(a.ext, ("Áudio", "*" + a.ext)), ("Todos os arquivos", "*.*")])
    else:
        path = filedialog.askdirectory(parent=root, title=a.title or "Escolher pasta",
                                       initialdir=initialdir, mustexist=False)
    root.destroy()
    sys.stdout.write(path or "")


if __name__ == "__main__":
    main()
