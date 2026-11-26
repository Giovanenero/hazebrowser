"""reCAPTCHA v2 com o hazebrowser na pagina de demonstracao do Google: clica na caixinha; se vier desafio de
imagens, resolve pelo caminho de audio (acessibilidade): icone do fone -> MP3 -> transcricao local.

O transcritor NAO faz parte da biblioteca: aqui usamos faster-whisper local (modelo 'small', int8). E so uma
funcao bytes_do_mp3 -> texto; da para trocar por qualquer outra.

Repete ate N vezes (navegador novo a cada vez) para cair em desafio; --proxies troca a saida a cada rodada
(IP estrangeiro costuma receber mais desafio). As saidas vem de variaveis de ambiente PROXY_01, PROXY_02...
no formato host:porta:usuario:senha (ou a palavra 'direto' para sair sem proxy).

Uso:
  pip install faster-whisper
  python testes/t_recaptcha_audio.py --rodadas 6 --proxies direto
  python testes/t_recaptcha_audio.py --rodadas 6 --proxies direto PROXY_01 PROXY_02
"""
import argparse
import json
import os
import pathlib
import sys
import threading
import time

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from hazebrowser import Navegador, recaptcha  # noqa: E402

DEMO = "https://www.google.com/recaptcha/api2/demo"
_trava = threading.Lock()
_transcritor = None


def transcrever(mp3: bytes) -> str:
    """faster-whisper local (um modelo so, protegido por trava: varias janelas podem pedir ao mesmo tempo).

    O reCAPTCHA de audio fala numeros/palavras em ingles; o modelo 'small' basta. Troque por outro motor de
    fala-para-texto se quiser.
    """
    global _transcritor
    with _trava:
        if _transcritor is None:
            from faster_whisper import WhisperModel
            _transcritor = WhisperModel("small", device="cpu", compute_type="int8")
        tmp = pathlib.Path(AQUI, f"_audio_{threading.get_ident()}.mp3")
        tmp.write_bytes(mp3)
        try:
            segmentos, _ = _transcritor.transcribe(str(tmp), language="en")
            return " ".join(s.text for s in segmentos).strip()
        finally:
            tmp.unlink(missing_ok=True)


def _saidas(nomes: list[str]) -> list[tuple[str, str | None]]:
    """Resolve ['direto', 'PROXY_01', ...] em [(nome, proxy_ou_None), ...], lendo os proxies do ambiente."""
    out: list[tuple[str, str | None]] = []
    for n in nomes:
        if n in ("direto", "direct", "none"):
            out.append(("direto", None))
        else:
            valor = os.environ.get(n)
            if not valor:
                print(f"aviso: variavel de ambiente {n} nao definida; pulando", file=sys.stderr)
                continue
            out.append((n, valor))
    return out or [("direto", None)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=6)
    ap.add_argument("--proxies", nargs="+", default=["direto"])
    a = ap.parse_args()
    saidas = _saidas(a.proxies)
    for i in range(a.rodadas):
        nome, proxy = saidas[i % len(saidas)]
        t0 = time.time()
        passos = []
        with Navegador(proxy=proxy) as nav:
            nav.aba.ir(DEMO)
            r = recaptcha.clicar_caixinha(nav.aba, transcrever=transcrever, log=passos.append)
            enviado = None
            if r.startswith("ok"):                           # confere no servidor do Google: envia o formulario
                nav.aba.clicar("#recaptcha-demo-submit")
                time.sleep(2.5)
                txt = nav.aba.js("document.body.innerText") or ""
                enviado = any(s in txt for s in ("Verification Success", "Verificação concluída", "Hooray", "Uhu"))
        print(json.dumps({"rodada": i + 1, "saida": nome, "resultado": r, "formulario_aceito": enviado,
                          "passos": passos, "s": round(time.time() - t0, 1)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
