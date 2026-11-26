"""Bateria de sites publicos de deteccao de robo, 1 visita em cada, com o motor completo.

Cada site: abre, mexe o mouse e rola como quem le, espera o veredito e extrai o resultado do texto da pagina.
Uso: python testes/t_bateria_sites.py [--entrada cdp|sistema] [--so nome] [--saida arquivo.json]
       [--navegador chrome|edge] [--fuso America/New_York] [--idioma en-US] [--semente N]
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hazebrowser import Estilo, Navegador  # noqa: E402


def ler_como_gente(aba, segundos=4):
    aba.mouse.passear(n=2)
    aba.mouse.rolar(400)
    time.sleep(segundos / 2)
    aba.mouse.rolar(-200)
    time.sleep(segundos / 2)


def deviceandbrowserinfo(aba):
    aba.ir("https://deviceandbrowserinfo.com/are_you_a_bot")
    ler_como_gente(aba, 2)
    txt = aba.esperar_js("(() => { const t = document.body.innerText; return /\"isBot\"/.test(t) ? t : null })()",
                         timeout=60)
    j = json.loads(re.search(r'\{\s*"isBot".*?\}\s*\}', txt, re.S).group(0))
    return {"robo": j["isBot"], "sinais_ligados": [k for k, v in j["details"].items() if v]}


def sannysoft(aba):
    aba.ir("https://bot.sannysoft.com/")
    ler_como_gente(aba, 3)
    r = aba.js("""(() => { const out = {falhas: [], avisos: [], ok: 0};
      for (const td of document.querySelectorAll('td')) {
        const c = td.className || '', nome = (td.previousElementSibling || {}).innerText || '';
        if (/failed/.test(c)) out.falhas.push(nome.trim() + ': ' + td.innerText.trim().slice(0, 60));
        else if (/warn/.test(c)) out.avisos.push(nome.trim() + ': ' + td.innerText.trim().slice(0, 60));
        else if (/passed/.test(c)) out.ok++; }
      return out; })()""")
    return {"robo": bool(r["falhas"]), **r}


def creepjs(aba):
    aba.ir("https://abrahamjuliot.github.io/creepjs/")
    ler_como_gente(aba, 4)
    txt = aba.esperar_js("(() => { const t = document.body.innerText; "
                         "return /\\d+% like headless/.test(t) ? t : null })()", timeout=90)
    time.sleep(3)
    txt = aba.js("document.body.innerText")
    pct = {k: int(v) for v, k in re.findall(r"(\d+)% (like headless|headless|stealth)", txt)}
    return {"robo": pct.get("headless", 0) > 0 or pct.get("stealth", 0) > 0, "percentuais": pct}


def browserscan(aba):
    aba.ir("https://www.browserscan.net/bot-detection")
    time.sleep(3)
    aba.esperar_responder(timeout=150)      # a pagina trava o renderer ~1 min com os testes dela
    ler_como_gente(aba, 4)
    txt = aba.js("document.body.innerText")
    geral = re.search(r"Test Results:\s*\n?\s*(\w+)", txt)
    itens = dict(re.findall(r"\n([A-Z][A-Za-z .]+?)\n(Normal|Abnormal|Robot|Unknown)\b", txt))
    return {"robo": not geral or geral.group(1) != "Normal", "geral": geral.group(1) if geral else None,
            "itens_nao_normais": {k: v for k, v in itens.items() if v != "Normal"},
            "itens_avaliados": len(itens), "cdp": itens.get("Chrome DevTools Protocol")}


def botd(aba):
    aba.ir("https://fingerprintjs.github.io/BotD/main/")
    ler_como_gente(aba, 2)
    txt = aba.esperar_js("(() => { const t = document.body.innerText; return /\"bot\"\\s*:/.test(t) ? t : null })()",
                         timeout=40)
    m = re.search(r'"bot"\s*:\s*(true|false)', txt)
    k = re.search(r'"botKind"\s*:\s*"([^"]+)"', txt)
    return {"robo": m and m.group(1) == "true", "tipo": k.group(1) if k else None}


SITES = {"deviceandbrowserinfo": deviceandbrowserinfo, "sannysoft": sannysoft, "creepjs": creepjs,
         "browserscan": browserscan, "botd": botd}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="cdp", choices=["cdp", "sistema"])
    ap.add_argument("--so")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--saida")
    ap.add_argument("--navegador", default="auto", choices=["auto", "chrome", "edge"])
    ap.add_argument("--fuso")
    ap.add_argument("--idioma")
    ap.add_argument("--semente", type=int, help="estilo de uma identidade (humano.Estilo.sortear)")
    a = ap.parse_args()
    res = {}
    for nome, f in SITES.items():
        if a.so and nome != a.so:
            continue
        try:
            with Navegador(entrada=a.entrada, headless=a.headless, navegador=a.navegador, fuso=a.fuso,
                           idioma=a.idioma, estilo=Estilo.sortear(a.semente) if a.semente else None) as nav:
                res[nome] = f(nav.aba)
        except Exception as e:                               # noqa: BLE001
            res[nome] = {"erro": f"{type(e).__name__}: {e}"[:300]}
        print(nome, json.dumps(res[nome], ensure_ascii=False), flush=True)
    if a.saida:
        with open(a.saida, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
