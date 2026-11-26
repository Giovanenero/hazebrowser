"""Teste comportamental em https://fingerprint-scan.com/behavior.

O site mede mouse, cliques, foco e ritmo de digitacao num formulario de login de teste e devolve uma nota de robo
(0-100) com o motivo por categoria (hardware, navegador, rede, comportamento).

Uso: python testes/t_fingerprint_scan.py [--rodadas N] [--saida arquivo.json] [--entrada cdp|sistema]
       [--navegador chrome|edge] [--fuso America/New_York] [--idioma en-US] [--semente N]
"""
import argparse
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hazebrowser import Navegador  # noqa: E402

URL = "https://fingerprint-scan.com/behavior"


def rodada(entrada: str, perfil: str | None, variante: str = "padrao", **kw) -> dict:
    """variante: padrao (3 cliques) | tab (Tab entre campos, Enter para enviar) | calmo (mais passeio e pausas).
    kw: repassado ao Navegador (navegador, fuso, idioma, estilo)."""
    with Navegador(perfil=perfil, entrada=entrada, **kw) as nav:
        aba = nav.aba
        aba.ir(URL)
        aba.esperar("#behavior-email", timeout=30)
        time.sleep(random.uniform(1.5, 3.0))                 # "le" a pagina
        calmo = variante == "calmo"
        aba.mouse.passear(n=random.randint(4, 6) if calmo else random.randint(2, 4))
        ritmo = 1.25 if calmo else 1.0
        email = f"motor.teste{random.randint(100, 999)}@example.com"
        senha = "Senha#Forte2026"
        if variante in ("tab", "tab_mouse", "tab_clique"):
            aba.digitar("#behavior-email", email)
            time.sleep(random.uniform(0.3, 0.8))
            if variante == "tab_mouse":                      # mesmo fluxo de 1 clique, com muito mais mouse
                aba.mouse.passear(n=4)
            aba.teclado.tecla("Tab")
            time.sleep(random.uniform(0.3, 0.8))
            aba.teclado.digitar(senha)
            time.sleep(random.uniform(0.4, 1.0))
            if variante == "tab_clique":                     # envia clicando no botao
                aba.clicar("button[type=submit]")
            else:
                aba.teclado.tecla("Enter")
        elif variante == "clique_enter":                     # clica nos dois campos, envia com Enter
            aba.principal.clicar("#behavior-email")
            aba.teclado.digitar(email)
            time.sleep(random.uniform(0.4, 1.2))
            aba.principal.clicar("#behavior-password")
            aba.teclado.digitar(senha)
            time.sleep(random.uniform(0.4, 1.0))
            aba.teclado.tecla("Enter")
        else:
            aba.principal.clicar("#behavior-email")
            aba.teclado.digitar(email, ritmo=ritmo)
            time.sleep(random.uniform(0.4, 1.2) * (2 if calmo else 1))
            if calmo:
                aba.mouse.passear(n=2)
            aba.principal.clicar("#behavior-password")
            aba.teclado.digitar(senha, ritmo=ritmo)
            time.sleep(random.uniform(0.5, 1.5) * (2 if calmo else 1))
            aba.clicar("button[type=submit]")
        try:
            txt = aba.esperar_js(
                "(() => { const t = document.body.innerText; "
                "return /collected successfully|Collection failed/.test(t) ? t : null })()", timeout=60)
        except Exception:                                    # noqa: BLE001
            pasta = os.environ.get("MOTOR_SAIDA") or os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "laboratorio", "resultados")
            png = os.path.join(pasta, f"fps_travou_{int(time.time())}.png")
            os.makedirs(os.path.dirname(png), exist_ok=True)
            aba.captura(png)
            return {"entrada": entrada, "nota": None, "falhou": True, "categorias": [], "motivos": None,
                    "sinais": None, "ip": None, "proxy_recente": None, "captura": png,
                    "valores": [aba.valor("#behavior-email"), len(aba.valor("#behavior-password") or "")]}
        time.sleep(1.0)
        txt = aba.js("document.body.innerText")
        m = re.search(r"Bot score\s*(\d+)/100", txt)
        nota = int(m.group(1)) if m else None
        categorias = re.findall(r"(Hardware / OS|Browser|Network / proxy|Behaviour):\s*(LOW|MEDIUM|HIGH)(?:\s*\+(\d+))?",
                                txt)
        # motivos detalhados: o site publica em window.FINGERPRINT_SCAN (mundo da pagina). Lido so DEPOIS da
        # analise terminar, entao a leitura nao influencia a nota.
        detalhe = aba.js_pagina("JSON.parse(JSON.stringify({reasons: window.FINGERPRINT_SCAN?.reasons, "
                                "signals: window.FINGERPRINT_SCAN?.signals, botScore: window.FINGERPRINT_SCAN?.botScore}))")
        return {"entrada": entrada, "nota": nota, "falhou": "Collection failed" in txt,
                "categorias": [{"categoria": c, "nivel": n, "pontos": int(p or 0)} for c, n, p in categorias],
                "motivos": (detalhe or {}).get("reasons"), "sinais": (detalhe or {}).get("signals"),
                "ip": (re.search(r"IP address\s*\n([^\n]+)", txt) or [None, None])[1],
                "proxy_recente": (re.search(r"Recent proxy activity\s*\n([^\n]+)", txt) or [None, None])[1]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=1)
    ap.add_argument("--entrada", default="cdp", choices=["cdp", "sistema"])
    ap.add_argument("--variante", default="padrao", choices=["padrao", "tab", "tab_mouse", "tab_clique", "clique_enter", "calmo"])
    ap.add_argument("--saida")
    ap.add_argument("--navegador", default="auto", choices=["auto", "chrome", "edge"])
    ap.add_argument("--fuso")
    ap.add_argument("--idioma")
    ap.add_argument("--semente", type=int, help="estilo de uma identidade (humano.Estilo.sortear)")
    a = ap.parse_args()
    from hazebrowser import Estilo
    kw = {"navegador": a.navegador, "fuso": a.fuso, "idioma": a.idioma,
          "estilo": Estilo.sortear(a.semente) if a.semente else None}
    res = []
    for i in range(a.rodadas):
        r = rodada(a.entrada, None, a.variante, **kw)
        r["variante"] = a.variante
        sinais_robo = ((r.get("sinais") or {}).get("botSignals") or {})
        print(json.dumps({"rodada": i + 1, "nota": r["nota"], "falhou": r["falhou"],
                          "categorias": {c["categoria"]: f"{c['nivel']}+{c['pontos']}" for c in r["categorias"]},
                          "ip": r["ip"], "proxy_recente": r["proxy_recente"],
                          "sinais_robo_ligados": [k for k, v in sinais_robo.items()
                                                  if v is True or (isinstance(v, dict) and v.get("detected"))]},
                         ensure_ascii=False), flush=True)
        res.append(r)
    if a.saida:
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()


