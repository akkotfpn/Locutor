"""Traz janelas para a frente no Windows.

O servidor do Locutor roda em segundo plano, então o Windows não deixa que as janelas abertas
por ele (Explorer, caixas de "Salvar como") roubem o foco: elas abriam atrás do app.
Aqui usamos o truque de anexar a fila de entrada da janela ativa para liberar o foco.
"""
import sys
import time

IS_WIN = sys.platform.startswith("win")


def _api():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    return ctypes, wintypes, user32, kernel32


def force_foreground(hwnd: int) -> bool:
    if not IS_WIN or not hwnd:
        return False
    ctypes, _, user32, kernel32 = _api()
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        me = kernel32.GetCurrentThreadId()
        attached = bool(fg_tid) and fg_tid != me and user32.AttachThreadInput(me, fg_tid, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if attached:
            user32.AttachThreadInput(me, fg_tid, False)
        if user32.GetForegroundWindow() != hwnd:
            # plano B: um toque "fantasma" na tecla Alt libera o SetForegroundWindow
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
        return user32.GetForegroundWindow() == hwnd
    except Exception:  # noqa: BLE001
        return False


def explorer_windows() -> list:
    """Janelas do Explorer visíveis, na ordem em que estão empilhadas (a de cima primeiro)."""
    if not IS_WIN:
        return []
    ctypes, wintypes, user32, _ = _api()
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "CabinetWClass" and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(260)
            user32.GetWindowTextW(hwnd, title, 260)
            found.append((hwnd, title.value))
        return True

    user32.EnumWindows(proto(cb), 0)
    return found


def focus_explorer(folder_name: str, before: set, timeout: float = 3.0):
    """Depois de abrir o Explorer, espera a janela aparecer e traz para a frente."""
    if not IS_WIN:
        return
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.15)
        wins = explorer_windows()
        new = [h for h, _ in wins if h not in before]
        target = new[0] if new else next((h for h, t in wins if folder_name and folder_name.lower() in t.lower()), None)
        if target:
            time.sleep(0.15)
            force_foreground(target)
            return
