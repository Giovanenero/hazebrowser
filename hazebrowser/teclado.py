"""Layout do teclado: que tecla fisica (code), com que modificador, produz cada caractere.

O site le o layout pelo navigator.keyboard.getLayoutMap() (o fingerprint-scan mostra isso). Se o robo digita 'ç' com
o code de um teclado americano num Chrome ABNT2, o evento contradiz o layout. Por isso o layout vem do PROPRIO
Windows (ToUnicodeEx em todas as teclas), igual ao que o Chrome usa. Fora do Windows cai no layout americano.

Acentos (á, ã, ê...) saem como na mao: tecla morta (´ ~ ^ ` ¨) e depois a letra.
"""
from __future__ import annotations

import sys
import unicodedata
from dataclasses import dataclass

# scancode (conjunto 1) -> KeyboardEvent.code
SCAN_CODE = {
    0x01: "Escape", 0x02: "Digit1", 0x03: "Digit2", 0x04: "Digit3", 0x05: "Digit4", 0x06: "Digit5", 0x07: "Digit6",
    0x08: "Digit7", 0x09: "Digit8", 0x0A: "Digit9", 0x0B: "Digit0", 0x0C: "Minus", 0x0D: "Equal", 0x0E: "Backspace",
    0x0F: "Tab", 0x10: "KeyQ", 0x11: "KeyW", 0x12: "KeyE", 0x13: "KeyR", 0x14: "KeyT", 0x15: "KeyY", 0x16: "KeyU",
    0x17: "KeyI", 0x18: "KeyO", 0x19: "KeyP", 0x1A: "BracketLeft", 0x1B: "BracketRight", 0x1C: "Enter",
    0x1D: "ControlLeft", 0x1E: "KeyA", 0x1F: "KeyS", 0x20: "KeyD", 0x21: "KeyF", 0x22: "KeyG", 0x23: "KeyH",
    0x24: "KeyJ", 0x25: "KeyK", 0x26: "KeyL", 0x27: "Semicolon", 0x28: "Quote", 0x29: "Backquote", 0x2A: "ShiftLeft",
    0x2B: "Backslash", 0x2C: "KeyZ", 0x2D: "KeyX", 0x2E: "KeyC", 0x2F: "KeyV", 0x30: "KeyB", 0x31: "KeyN",
    0x32: "KeyM", 0x33: "Comma", 0x34: "Period", 0x35: "Slash", 0x36: "ShiftRight", 0x37: "NumpadMultiply",
    0x38: "AltLeft", 0x39: "Space", 0x3A: "CapsLock", 0x4A: "NumpadSubtract", 0x4E: "NumpadAdd",
    0x53: "NumpadDecimal", 0x56: "IntlBackslash", 0x73: "IntlRo", 0x7E: "NumpadComma",
}

# teclas de controle: nome -> (vk, code, texto, estendida)
ESPECIAIS = {
    "Enter": (0x0D, "Enter", "\r", False), "Tab": (0x09, "Tab", "", False), "Backspace": (0x08, "Backspace", "", False),
    "Escape": (0x1B, "Escape", "", False), "Delete": (0x2E, "Delete", "", True), "Home": (0x24, "Home", "", True),
    "End": (0x23, "End", "", True), "PageUp": (0x21, "PageUp", "", True), "PageDown": (0x22, "PageDown", "", True),
    "ArrowLeft": (0x25, "ArrowLeft", "", True), "ArrowUp": (0x26, "ArrowUp", "", True),
    "ArrowRight": (0x27, "ArrowRight", "", True), "ArrowDown": (0x28, "ArrowDown", "", True),
    "Shift": (0x10, "ShiftLeft", "", False), "Control": (0x11, "ControlLeft", "", False),
    "Alt": (0x12, "AltLeft", "", False),
}

# acento combinante (NFD) -> caractere da tecla morta
MORTAS = {"́": "´", "̀": "`", "̂": "^", "̃": "~", "̈": "¨"}


@dataclass(frozen=True)
class Golpe:
    """Um aperto de tecla."""
    code: str
    vk: int
    key: str            # KeyboardEvent.key no keydown ('Dead' para tecla morta)
    texto: str          # o que entra no campo ('' para tecla morta/controle)
    shift: bool = False
    altgr: bool = False
    morta: bool = False
    key_solta: str = ""  # key no keyup (difere no acento: keydown 'á', keyup 'a')

    @property
    def key_up(self):
        return self.key_solta or self.key


def _layout_windows() -> dict[str, tuple[int, int, bool, bool, bool]]:
    """caractere -> (vk, scancode, shift, altgr, morta), lido do layout ativo do Windows."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    u.GetKeyboardLayout.restype = wintypes.HKL
    u.ToUnicodeEx.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
                              ctypes.c_int, wintypes.UINT, wintypes.HKL)
    u.MapVirtualKeyExW.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.HKL)
    hkl = u.GetKeyboardLayout(0)
    out: dict[str, tuple[int, int, bool, bool, bool]] = {}
    estado = (ctypes.c_ubyte * 256)()
    buf = ctypes.create_unicode_buffer(8)
    for shift, altgr in ((False, False), (True, False), (False, True)):
        for i in range(256):
            estado[i] = 0
        if shift:
            estado[0x10] = estado[0xA0] = 0x80
        if altgr:
            estado[0x11] = estado[0xA2] = estado[0x12] = estado[0xA5] = 0x80
        for vk in range(0x08, 0xFF):
            if vk in (0x10, 0x11, 0x12) or 0x60 <= vk <= 0x6F:          # modificadores e teclado numerico
                continue
            scan = u.MapVirtualKeyExW(vk, 0, hkl)
            if not scan:
                continue
            n = u.ToUnicodeEx(vk, scan, estado, buf, 8, 0x4, hkl)     # 0x4 = nao mexe no estado do teclado
            if n == -1 or n == 1:
                ch = buf.value[:1]
                if ch and ch.isprintable() and ch not in out:
                    out[ch] = (vk, scan, shift, altgr, n == -1)
    return out


def _layout_us() -> dict[str, tuple[int, int, bool, bool, bool]]:
    base = "1234567890-=qwertyuiop[]asdfghjkl;'`\\zxcvbnm,./ "
    alto = '!@#$%^&*()_+QWERTYUIOP{}ASDFGHJKL:"~|ZXCVBNM<>? '
    scans = list(range(0x02, 0x0E)) + list(range(0x10, 0x1C)) + list(range(0x1E, 0x2A)) + [0x2B] + \
        list(range(0x2C, 0x36)) + [0x39]
    vks = [ord(c) for c in "1234567890"] + [189, 187] + [ord(c) for c in "QWERTYUIOP"] + [219, 221] + \
        [ord(c) for c in "ASDFGHJKL"] + [186, 222, 192, 220] + [ord(c) for c in "ZXCVBNM"] + [188, 190, 191, 32]
    out = {}
    for b, a, s, v in zip(base, alto, scans, vks):
        out.setdefault(b, (v, s, False, False, False))
        out.setdefault(a, (v, s, True, False, False))
    return out


class Layout:
    def __init__(self):
        try:
            self._mapa = _layout_windows() if sys.platform == "win32" else _layout_us()
        except Exception:                                    # noqa: BLE001
            self._mapa = _layout_us()
        if " " not in self._mapa:
            self._mapa[" "] = (0x20, 0x39, False, False, False)

    def _golpe(self, ch: str, key_solta: str = "") -> Golpe | None:
        m = self._mapa.get(ch)
        if not m:
            return None
        vk, scan, shift, altgr, morta = m
        code = SCAN_CODE.get(scan, "")
        return Golpe(code=code, vk=vk, key="Dead" if morta else ch, texto="" if morta else ch, shift=shift,
                     altgr=altgr, morta=morta, key_solta=key_solta)

    def golpes(self, ch: str) -> list[Golpe] | None:
        """Sequencia de teclas para produzir `ch`, ou None se o layout nao tem como (usar insercao direta)."""
        if ch == "\n":
            vk, code, txt, _ = ESPECIAIS["Enter"]
            return [Golpe(code, vk, "Enter", txt)]
        g = self._golpe(ch)
        if g and not g.morta:
            return [g]
        dec = unicodedata.normalize("NFD", ch)
        if len(dec) == 2 and dec[1] in MORTAS:
            morta = self._golpe(MORTAS[dec[1]])
            base = self._golpe(dec[0])
            if morta and morta.morta and base:
                # keydown da letra ja vem com o caractere composto; o keyup volta a letra simples
                comp = Golpe(base.code, base.vk, ch, ch, base.shift, base.altgr, False, key_solta=dec[0])
                return [morta, comp]
        return None

    def especial(self, nome: str) -> Golpe:
        vk, code, txt, _ = ESPECIAIS[nome]
        return Golpe(code, vk, nome, txt)

    def code_de(self, ch: str) -> str:
        g = self._golpe(ch)
        return g.code if g else ""
