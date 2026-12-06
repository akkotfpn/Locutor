"""Gera o Locutor.exe (inicializador leve) com o compilador C# que já vem no Windows."""
import logging
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "Locutor.exe"
SRC = ROOT / "tools" / "Launcher.cs"
ICON = ROOT / "assets" / "locutor.ico"
log = logging.getLogger("locutor.launcher")
NO_WINDOW = 0x08000000


def find_csc():
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for fw in ("Framework64", "Framework"):
        p = Path(windir) / "Microsoft.NET" / fw / "v4.0.30319" / "csc.exe"
        if p.exists():
            return p
    return None


def needs_build() -> bool:
    return sys.platform.startswith("win") and SRC.exists() and (
        not EXE.exists() or EXE.stat().st_mtime < SRC.stat().st_mtime)


def build() -> bool:
    csc = find_csc()
    if not csc:
        log.info("csc.exe não encontrado; mantendo os atalhos pelo pythonw")
        return False
    tmp = EXE.with_suffix(".new.exe")
    cmd = [str(csc), "/nologo", "/target:winexe", "/optimize+",
           f"/win32icon:{ICON}", f"/out:{tmp}", "/reference:System.Windows.Forms.dll", str(SRC)]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        log.error("falha ao gerar Locutor.exe: %s", r.stdout[-800:])
        return False
    try:
        os.replace(tmp, EXE)
    except OSError:  # o exe antigo pode estar em uso; tenta na próxima abertura
        log.info("Locutor.exe em uso; atualizo na próxima vez")
        return False
    shortcuts()
    log.info("Locutor.exe gerado")
    return True


def shortcuts() -> bool:
    ps1 = ROOT / "tools" / "criar_atalhos.ps1"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    log.info("atalhos: %s", (r.stdout or r.stderr).strip()[-300:])
    return r.returncode == 0


def desktop_dir() -> Path:
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(0, 0x10, 0, 0, buf)  # CSIDL_DESKTOPDIRECTORY
        if buf.value:
            return Path(buf.value)
    except Exception:  # noqa: BLE001
        pass
    return Path.home() / "Desktop"


def desktop_shortcut() -> Path:
    return desktop_dir() / "Locutor.lnk"


def ensure():
    if not sys.platform.startswith("win"):
        return
    try:
        old = ROOT / "Locutor.bat"  # o instalador agora se chama Instalar.bat
        if old.exists() and (ROOT / "Instalar.bat").exists():
            old.unlink()
    except OSError:
        pass
    try:
        if needs_build():
            build()
        if not desktop_shortcut().exists():
            shortcuts()
            log.info("atalho da Área de Trabalho recriado")
    except Exception:  # noqa: BLE001
        log.exception("falha ao preparar o Locutor.exe/atalhos")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ensure()
