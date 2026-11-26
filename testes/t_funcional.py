"""Testes funcionais do motor numa pagina local (testes/laboratorio/funcional.html):
<select>, envio de arquivo, mascara de campo, shadow DOM fechado, iframe, ancora (#), elemento fora da tela.

Uso: python testes/t_funcional.py
"""
import os
import pathlib
import sys
import tempfile
import time

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from hazebrowser import Navegador  # noqa: E402

PAGINA = (AQUI / "laboratorio" / "funcional.html").as_uri()
resultados = []


def caso(nome, f):
    t = time.time()
    try:
        obs = f()
        ok = obs is True or (isinstance(obs, tuple) and obs[0])
        resultados.append((nome, ok, obs if not isinstance(obs, tuple) else obs[1], round(time.time() - t, 1)))
    except Exception as e:                                   # noqa: BLE001
        resultados.append((nome, False, f"{type(e).__name__}: {e}"[:200], round(time.time() - t, 1)))


with Navegador() as nav:
    aba = nav.aba
    aba.ir(PAGINA)

    def selecionar():
        aba.selecionar("#tipo", texto="Opção A")
        v = aba.valor("#tipo")
        return v == "prc" and aba.principal.atributo("#tipo", "data-trusted") == "true", v

    def arquivo():
        p = os.path.join(tempfile.gettempdir(), "hazebrowser_teste.txt")
        with open(p, "w") as f:
            f.write("abc")
        aba.enviar_arquivo("#arq", p)
        time.sleep(0.3)
        t = aba.texto("#arq_nome")
        return t == "hazebrowser_teste.txt:3 T", t

    def mascara():
        aba.digitar("#documento", "00012345620204058100")
        v = aba.valor("#documento")
        return v == "0001234-56.2020.4.05.8100", v

    def limpar_e_redigitar():
        aba.digitar("#documento", "11111112222333344445")
        v = aba.valor("#documento")
        return v == "1111111-22.2233.3.34.4445", v

    def mascara_rapida():
        t = time.time()
        aba.digitar("#documento", "00012345620204058100", modo="rapida")
        s, v = time.time() - t, aba.valor("#documento")
        aba.digitar("#documento", "00012345620204058100")        # padrao do Navegador (humana), para comparar
        s_h = time.time() - t - s
        return v == "0001234-56.2020.4.05.8100" and s < s_h, (v, f"rapida {s:.1f}s x humana {s_h:.1f}s")

    def maiusculas_rapida():
        aba.digitar("#sombra", "Texto Com MAIUSCULAS e ç!", modo="rapida")
        v = aba.js_pagina("window.__lerSombra()")
        return v == "Texto Com MAIUSCULAS e ç!", v

    def sombra_fechada():
        aba.digitar("#sombra", "texto na sombra")
        aba.clicar("#bsombra")
        v = aba.js_pagina("window.__lerSombra()")
        return v == "texto na sombra" and aba.texto("#bsombra") == "clicado T", (v, aba.texto("#bsombra"))

    def iframe():
        q = aba.quadro(nome="", url_contem="about:srcdoc")
        q.digitar("#dentro", "oi")
        q.clicar("#bdentro")
        return q.valor("#dentro") == "oi" and q.texto("#bdentro") == "ok", (q.valor("#dentro"), q.texto("#bdentro"))

    def ancora():
        aba.ir(PAGINA + "#secao2")              # mesma pagina: nao pode esperar documento novo
        return aba.url.endswith("#secao2"), aba.url

    def fora_da_tela():
        aba.clicar("#botao_longe")              # rola ate o elemento e clica
        return aba.texto("#botao_longe") == "clicado", aba.texto("#botao_longe")

    for nome, f in [("selecionar <select>", selecionar), ("enviar arquivo", arquivo), ("mascara de campo", mascara),
                    ("apagar e redigitar", limpar_e_redigitar), ("mascara de campo rapida", mascara_rapida),
                    ("maiusculas rapida", maiusculas_rapida), ("shadow DOM fechado", sombra_fechada),
                    ("iframe", iframe), ("ancora #", ancora), ("elemento fora da tela", fora_da_tela)]:
        caso(nome, f)

for nome, ok, obs, s in resultados:
    print(f"{'OK  ' if ok else 'FALHA'} {nome:24s} {s:5.1f}s  {obs}")
print(f"{sum(r[1] for r in resultados)}/{len(resultados)} ok")
