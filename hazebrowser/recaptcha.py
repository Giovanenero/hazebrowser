"""Caixinha "Não sou um robô" do reCAPTCHA v2: UM clique real (mouse do motor, isTrusted=true) e leitura do
resultado. Se o Google pedir o desafio de imagens, o caminho alternativo e o desafio de AUDIO (acessibilidade):
icone do fone -> MP3 -> transcricao local (quem chama passa a funcao; ex.: faster-whisper
local) -> resposta. Sem servico externo de captcha.

A caixinha fica num iframe de outra origem (google.com/recaptcha/.../anchor?...&size=normal). O clique vai na
posicao do iframe na pagina (o checkbox fica ~28 px da borda esquerda, no meio da altura); o estado e lido
dentro do iframe (#recaptcha-anchor aria-checked)."""
from __future__ import annotations

import random
import time

# iframe da caixinha visivel (o selo do reCAPTCHA invisivel tambem e um 'anchor', mas com size=invisible)
JS_CAIXA = """(() => { const f = [...document.querySelectorAll("iframe[src*='recaptcha'][src*='anchor']")]
    .find(f => f.src.includes('size=normal') || f.src.includes('size=compact'));
  if (!f) return null; const r = f.getBoundingClientRect();
  if (r.width < 50 || r.height < 50) return null;
  return {x: r.left, y: r.top, w: r.width, h: r.height} })()"""
JS_IMAGENS = """[...document.querySelectorAll("iframe[src*='recaptcha'][src*='bframe']")].some(f => {
    const r = f.getBoundingClientRect(); let e = f, ok = true;
    for (let i = 0; i < 4 && e; i++, e = e.parentElement) { const s = getComputedStyle(e);
      if (s.visibility === 'hidden' || s.display === 'none' || +s.opacity === 0) ok = false }
    return ok && r.width > 100 && r.height > 100 })"""


def caixa(aba) -> dict | None:
    try:
        return aba.principal.js(JS_CAIXA)
    except Exception:                                        # noqa: BLE001
        return None


def marcada(aba) -> bool:
    try:
        q = aba.quadro(url_contem="size=normal", timeout=1)
        return q.atributo("#recaptcha-anchor", "aria-checked") == "true"
    except Exception:                                        # noqa: BLE001
        return False


def pediu_imagens(aba) -> bool:
    try:
        return bool(aba.principal.js(JS_IMAGENS))
    except Exception:                                        # noqa: BLE001
        return False


def _bframe(aba):
    """O bframe VISIVEL. MEDIDO 25/11 no CNA da OAB: a pagina tem dois reCAPTCHAs (o invisivel, sempre carregado,
    e o da caixinha do aviso), cada um com o seu bframe; pegar o primeiro levava ao do invisivel (escondido): o
    clique no fone nao fazia nada e o audio nunca aparecia."""
    try:
        return aba.quadro(url_contem="bframe", visivel=True, timeout=5)
    except Exception:                                        # noqa: BLE001
        return None


def _bloqueado(q) -> bool:
    """'Seu computador ou rede pode estar enviando consultas automaticas': o Google recusa o audio."""
    try:
        return bool(q.js("(() => { const e = document.querySelector('.rc-doscaptcha-body');"
                         " return !!(e && e.offsetHeight) })()"))
    except Exception:                                        # noqa: BLE001
        return False


def _erro_resposta(q) -> bool:
    """'Varias respostas corretas sao necessarias' / 'Tente novamente': a resposta do audio foi recusada."""
    try:
        return bool(q.js("(() => { const e = document.querySelector('.rc-audiochallenge-error-message');"
                         " return !!(e && e.offsetHeight && e.innerText.trim()) })()"))
    except Exception:                                        # noqa: BLE001
        return False


def resolver_audio(aba, transcrever, tentativas: int = 3, log=None) -> str:
    """Desafio de imagens na tela -> troca para o desafio de AUDIO (icone do fone), baixa o MP3 pelo proprio frame
    do Google (cookies da sessao), transcreve com `transcrever(bytes) -> str` (ex.: faster-whisper local) e digita
    a resposta. Cada nova tentativa pede outro audio (botao de recarregar).
    Devolve 'ok', 'bloqueado' (Google recusou: consultas automaticas) ou 'falhou'."""
    escrever = log or (lambda *_: None)
    q = _bframe(aba)
    if q is None:
        return "falhou"
    if _bloqueado(q):
        return "bloqueado"
    time.sleep(random.uniform(0.8, 1.6))                     # pessoa olha as imagens e desiste
    q.clicar("#recaptcha-audio-button")
    for n in range(1, tentativas + 1):
        src, fim = None, time.time() + 15
        while time.time() < fim and not src:
            time.sleep(0.5)
            if _bloqueado(q):
                return "bloqueado"
            src = q.atributo("#audio-source", "src")
        if not src:
            escrever(f"audio {n}: o player nao montou")
            return "falhou"
        try:
            mp3 = q.baixar(src)
        except Exception as e:                               # noqa: BLE001
            escrever(f"audio {n}: download falhou ({e})")
            mp3 = b""
        if len(mp3) < 800:
            escrever(f"audio {n}: arquivo suspeito ({len(mp3)} bytes)")
            return "bloqueado" if mp3 else "falhou"
        resposta = transcrever(mp3)
        escrever(f"audio {n}: {len(mp3)} bytes -> {resposta!r}")
        if resposta:
            time.sleep(random.uniform(0.5, 1.2))             # tempo de ouvir
            q.digitar("#audio-response", resposta)
            time.sleep(random.uniform(0.3, 0.8))
            q.clicar("#recaptcha-verify-button")
            fim, errou = time.time() + 8, False
            while time.time() < fim:
                time.sleep(0.4)
                if marcada(aba):
                    return "ok"
                if _bloqueado(q):
                    return "bloqueado"
                if _erro_resposta(q):
                    errou = True
                    break
                # MEDIDO 25/11 no CNA da OAB: aceita a resposta, o site fecha o aviso e refaz a pesquisa na hora;
                # a caixinha some junto e o 'marcada' nunca ve o check. Desafio fechado sem erro = aceito.
                if not pediu_imagens(aba) and not caixa(aba):
                    escrever(f"audio {n}: aceito (o site fechou o desafio)")
                    return "ok"
            escrever(f"audio {n}: resposta nao aceita" + (" (Google pediu outra)" if errou else ""))
        if n < tentativas:
            try:
                if not _erro_resposta(q):                    # errou: o Google ja trocou o audio sozinho
                    q.clicar("#recaptcha-reload-button")     # outro audio no mesmo desafio
                time.sleep(random.uniform(0.6, 1.2))
            except Exception as e:                           # noqa: BLE001
                escrever(f"audio {n}: nao consegui pedir outro audio ({type(e).__name__})")
                return "falhou"
            q = _bframe(aba) or q
    return "falhou"


def clicar_caixinha(aba, timeout: float = 20, transcrever=None, log=None) -> str:
    """Espera a caixinha aparecer, clica uma vez e espera o veredito.
    Devolve 'ok' (marcada), 'ok_audio' (veio desafio de imagens e o audio resolveu), 'imagens' (veio desafio e
    nao ha transcrever), 'audio_bloqueado', 'audio_falhou', 'sem_caixinha' ou 'sem_veredito'."""
    r = _clicar_caixinha(aba, timeout)
    if r == "imagens" and transcrever is not None:
        a = resolver_audio(aba, transcrever, log=log)
        return "ok_audio" if a == "ok" else f"audio_{a}"
    return r


def _clicar_caixinha(aba, timeout: float = 20) -> str:
    fim = time.time() + timeout
    c = None
    while time.time() < fim and not c:
        c = caixa(aba)
        if not c:
            time.sleep(0.3)
    if not c:
        return "sem_caixinha"
    time.sleep(random.uniform(0.6, 1.4))                     # pessoa le a mensagem antes de clicar
    c = caixa(aba) or c
    aba.mouse.clicar(c["x"] + min(28, c["w"] / 2) + random.uniform(-4, 4),
                     c["y"] + c["h"] / 2 + random.uniform(-4, 4), largura_alvo=24)
    while time.time() < fim:
        time.sleep(0.4)
        if marcada(aba):
            return "ok"
        if pediu_imagens(aba):
            return "imagens"
    return "sem_veredito"
