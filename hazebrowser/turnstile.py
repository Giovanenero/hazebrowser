"""Passa o Turnstile do Cloudflare com o motor proprio: UM clique real no checkbox (Input.* pelo CDP, isTrusted=true,
mouse em bezier do nucleo), espera o token. Nao forja token nem usa solver externo - mesma ideia do TRF4_V2/turnstile.py
e do TRF2/autenticacao.py, mas sobre o Chrome real controlado por CDP limpo (sem Runtime.enable).

O desafio fica num iframe de outra origem (challenges.cloudflare.com). O motor ja o enxerga como frame; para o clique,
porem, basta a posicao do WIDGET na pagina (o div.cf-turnstile / [data-sitekey]): o checkbox renderiza no canto
esquerdo-centro dele. Assim nao dependemos de entrar no iframe do Cloudflare para clicar."""
from __future__ import annotations

import time

JS_TOKEN = ("(window.bolCloudflareSucess === true) || "
            "(((document.querySelector(\"[name='cf-turnstile-response']\")||{}).value)||'').length > 20")
JS_VALOR = "(((document.querySelector(\"[name='cf-turnstile-response']\")||{}).value)||'')"
SEL_WIDGET = "div.cf-turnstile, [data-sitekey], iframe[src*='challenges.cloudflare']"


def token_presente(aba) -> bool:
    try:
        return bool(aba.principal.js(JS_TOKEN))
    except Exception:                                        # noqa: BLE001
        return False


def ler_token(aba) -> str:
    try:
        return aba.principal.js(JS_VALOR) or ""
    except Exception:                                        # noqa: BLE001
        return ""


def passar(aba, timeout: float = 40, tentativas_clique: int = 3) -> bool:
    """Espera o widget, clica no checkbox e espera validar. True se o token veio.

    Alguns Turnstile validam sozinhos (passivos): por isso tenta o token antes de clicar.
    """
    fim = time.time() + timeout
    time.sleep(1.5)
    cliques = 0
    while time.time() < fim:
        if token_presente(aba):
            return True
        caixa = aba.principal.caixa(SEL_WIDGET, rolar=True)
        if not caixa or caixa["w"] <= 0:
            time.sleep(1.0)
            continue
        if cliques < tentativas_clique:
            # checkbox no canto esquerdo-centro do widget (~30 px da borda)
            x = caixa["x"] + min(30, caixa["w"] / 2)
            y = caixa["y"] + caixa["h"] / 2
            aba.mouse.clicar(x, y)
            cliques += 1
        # espera a validacao (o token aparece alguns segundos depois do clique)
        for _ in range(6):
            time.sleep(1.0)
            if token_presente(aba):
                return True
    return token_presente(aba)
