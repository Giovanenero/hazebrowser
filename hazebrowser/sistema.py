"""Entrada pelo sistema operacional (Windows SendInput): o cursor e o teclado de verdade.

Para o navegador, sao eventos identicos aos de uma pessoa (vem do driver, nao do CDP). Custo: o mouse da maquina e
um so - so uma sessao por vez pode usar este modo, e a janela do Chrome precisa estar na frente.

Uso pelo motor: Navegador(entrada="sistema"). As trajetorias, tempos e o layout do teclado sao os mesmos do modo CDP
(humano.py); muda so por onde o evento entra.
"""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

if sys.platform != "win32":                                   # pragma: no cover
    raise ImportError("entrada pelo sistema so existe no Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:                                                          # coordenadas em pixel fisico (tela com escala 125% etc.)
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:                                             # noqa: BLE001
    user32.SetProcessDPIAware()

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0001, 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_WHEEL, MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_VIRTUALDESK = 0x0800, 0x8000, 0x4000
KEYEVENTF_KEYUP, KEYEVENTF_EXTENDEDKEY = 0x0002, 0x0001
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.VkKeyScanExW.argtypes = (wintypes.WCHAR, wintypes.HKL)
user32.VkKeyScanExW.restype = ctypes.c_short
user32.MapVirtualKeyExW.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.HKL)
user32.GetKeyboardLayout.restype = wintypes.HKL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))


def _enviar(*itens: INPUT):
    arr = (INPUT * len(itens))(*itens)
    if user32.SendInput(len(itens), arr, ctypes.sizeof(INPUT)) != len(itens):
        raise OSError(f"SendInput recusou (erro {ctypes.get_last_error()}): janela de outro usuario/elevada?")


def _mouse(flags, dx=0, dy=0, data=0):
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    return i


def _tecla(vk, sobe=False):
    hkl = user32.GetKeyboardLayout(0)
    scan = user32.MapVirtualKeyExW(vk, 0, hkl)                # MAPVK_VK_TO_VSC
    flags = KEYEVENTF_KEYUP if sobe else 0
    if vk in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E):   # setas, Home/End, Ins/Del
        flags |= KEYEVENTF_EXTENDEDKEY
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


def cursor() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def mover_para(x: float, y: float):
    """Move o cursor para (x, y) em pixel fisico da area de trabalho virtual."""
    vx, vy = user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw, vh = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    nx = int(round((x - vx) * 65535 / max(vw - 1, 1)))
    ny = int(round((y - vy) * 65535 / max(vh - 1, 1)))
    _enviar(_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny))


def botao(desce: bool, direito: bool = False):
    if direito:
        _enviar(_mouse(MOUSEEVENTF_RIGHTDOWN if desce else MOUSEEVENTF_RIGHTUP))
    else:
        _enviar(_mouse(MOUSEEVENTF_LEFTDOWN if desce else MOUSEEVENTF_LEFTUP))


def roda(dentes: int):
    """Um 'dente' da roda = 120 (WHEEL_DELTA). Positivo rola para baixo."""
    _enviar(_mouse(MOUSEEVENTF_WHEEL, data=-120 * dentes))


def vk_de(ch: str) -> tuple[int, bool, bool, bool] | None:
    """(vk, shift, ctrl, alt) do caractere no layout ATUAL do Windows, ou None se precisa de tecla morta."""
    r = user32.VkKeyScanExW(ch, user32.GetKeyboardLayout(0))
    if r == -1:
        return None
    vk, est = r & 0xFF, (r >> 8) & 0xFF
    return vk, bool(est & 1), bool(est & 2), bool(est & 4)


def tecla(vk: int, desce: bool):
    _enviar(_tecla(vk, sobe=not desce))


def janela_frente(pid: int) -> bool:
    """A janela em primeiro plano e do processo `pid` (o Chrome que abrimos)?"""
    h = user32.GetForegroundWindow()
    p = wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value == pid


_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def janelas_do_processo(pid: int) -> list[int]:
    achadas = []

    def cb(h, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(h, buf, 64)
            if buf.value.startswith("Chrome_WidgetWin"):
                achadas.append(h)
        return True
    user32.EnumWindows(_ENUM(cb), 0)
    return achadas


def focar_janela(pid: int) -> bool:
    """Poe a janela do Chrome na frente. O Windows so deixa um processo roubar o foco logo depois de uma tecla; o
    truque padrao e soltar um Alt antes (nao digita nada)."""
    if janela_frente(pid):
        return True
    kernel32 = ctypes.WinDLL("kernel32")
    for h in janelas_do_processo(pid):
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)                            # SW_RESTORE
        # 1) anexa a fila de entrada da janela da frente e pede o foco (nao envia tecla nenhuma)
        fg = user32.GetForegroundWindow()
        t_fg = user32.GetWindowThreadProcessId(fg, None)
        t_eu = kernel32.GetCurrentThreadId()
        if t_fg and t_fg != t_eu:
            user32.AttachThreadInput(t_eu, t_fg, True)
        user32.BringWindowToTop(h)
        user32.SetForegroundWindow(h)
        if t_fg and t_fg != t_eu:
            user32.AttachThreadInput(t_eu, t_fg, False)
        time.sleep(0.15)
        if janela_frente(pid):
            return True
        # 2) ultimo recurso: um Alt solto libera o SetForegroundWindow
        tecla(VK_MENU, True)
        tecla(VK_MENU, False)
        user32.SetForegroundWindow(h)
        time.sleep(0.15)
        if janela_frente(pid):
            return True
    return janela_frente(pid)


def escala_sistema() -> float:
    """Escala da tela principal (1.25 = 125%)."""
    try:
        return ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100
    except Exception:                                         # noqa: BLE001
        return user32.GetDpiForSystem() / 96
