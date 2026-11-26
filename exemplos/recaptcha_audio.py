"""reCAPTCHA v2 pela caixinha e, se vier desafio de imagens, pelo áudio (faster-whisper local).

Precisa de: pip install faster-whisper
Veja também testes/t_recaptcha_audio.py (repete N vezes, troca proxy, confere no servidor do Google).
"""
from hazebrowser import Navegador, recaptcha

DEMO = "https://www.google.com/recaptcha/api2/demo"
_modelo = None


def transcrever(mp3: bytes) -> str:
    global _modelo
    if _modelo is None:
        from faster_whisper import WhisperModel
        _modelo = WhisperModel("small", device="cpu", compute_type="int8")
    with open("_audio.mp3", "wb") as f:
        f.write(mp3)
    segs, _ = _modelo.transcribe("_audio.mp3", language="en")
    return " ".join(s.text for s in segs).strip()


def main():
    with Navegador() as nav:
        nav.aba.ir(DEMO)
        r = recaptcha.clicar_caixinha(nav.aba, transcrever=transcrever, log=print)
        print("resultado:", r)   # ok | ok_audio | imagens | audio_bloqueado | audio_falhou | ...


if __name__ == "__main__":
    main()
