"""Identidades: (1) o jeito de mexer e digitar de cada identidade e constante entre sessoes e diferente das outras;
(2) o verificador de coerencia acha fuso/idioma que nao batem com o pais do IP.

Parte 1 roda o mesmo roteiro (cliques alternados + digitacao) em varias sessoes por estilo, na pagina local do
laboratorio, e mede o que um coletor de comportamento ve: intervalo entre teclas, tempo de tecla apertada, duracao
do movimento ate o alvo, pausa antes do clique, tempo de botao apertado, ponto do clique no botao.
Separacao = |media A - media B| / desvio entre sessoes da mesma identidade (>2: da para distinguir as duas).

Parte 2 consulta o IP de saida (cloudflare.com/cdn-cgi/trace) e confere fuso e idioma.

Uso: python testes/t_identidades.py [--sessoes 3] [--so comportamento|coerencia] [--saida arquivo.json]
"""
import argparse
import json
import os
import pathlib
import statistics as st
import sys
import tempfile
import time

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from hazebrowser import Estilo, Identidade, Navegador, coerencia  # noqa: E402

PAGINA = (AQUI / "laboratorio" / "entrada.html").as_uri()
TEXTOS = ["Joana Ribeiro, rua das Flores 128", "contato.teste@exemplo.com.br"]
ESTILOS = {"A": Estilo.sortear(101), "B": Estilo.sortear(202), "padrao": None}


def sessao(estilo) -> dict:
    with Navegador(estilo=estilo) as nav:
        aba = nav.aba
        aba.ir(PAGINA)
        time.sleep(0.6)
        aba.js("window.postMessage('limpar', '*')")
        time.sleep(0.3)
        aba.mouse.mover(300, 150)
        for _ in range(4):
            aba.clicar("#alvo")
            time.sleep(0.25)
            aba.clicar("#campo")
            time.sleep(0.25)
        for t in TEXTOS:
            aba.digitar("#campo", t)
            time.sleep(0.4)
            aba.clicar("#alvo")
            time.sleep(0.3)
        time.sleep(0.3)
        return json.loads(aba.js("document.getElementById('log').textContent") or "{}")


def medir(r: dict) -> dict:
    ev = r.get("eventos", [])
    kd = [e for e in ev if e["tipo"] == "keydown" and e["key"] not in ("Shift", "Dead", "Control", "Backspace")]
    iki = [b["t"] - a["t"] for a, b in zip(kd, kd[1:]) if b["t"] - a["t"] < 1500]
    desce, dwell = {}, []
    for e in ev:
        if e["tipo"] == "keydown":
            desce[e["code"]] = e["t"]
        elif e["tipo"] == "keyup" and e["code"] in desce:
            dwell.append(e["t"] - desce.pop(e["code"]))
    viagem, pausa, botao, ponto = [], [], [], []
    ultimo_up = t_down = None
    moves = []
    for e in ev:
        if e["tipo"] == "pointermove":
            moves.append(e)
        elif e["tipo"] == "mousedown":
            ms = [m for m in moves if ultimo_up is None or m["t"] > ultimo_up]
            if len(ms) > 3:
                viagem.append(ms[-1]["t"] - ms[0]["t"])
                pausa.append(e["t"] - ms[-1]["t"])
            if e.get("alvo") == "alvo":
                ponto.append(e["ox"] / 160)
            t_down = e["t"]
        elif e["tipo"] == "mouseup" and t_down is not None:
            botao.append(e["t"] - t_down)
            ultimo_up = e["t"]
            t_down = None
    med = (lambda x: round(st.median(x), 1) if x else None)
    return {"entre_teclas_ms": med(iki), "tecla_apertada_ms": med(dwell), "viagem_ms": med(viagem),
            "pausa_antes_clique_ms": med(pausa), "botao_apertado_ms": med(botao),
            "ponto_x_no_botao": round(st.median(ponto), 3) if ponto else None, "teclas": len(kd)}


def comportamento(n: int) -> dict:
    por = {}
    for nome, est in ESTILOS.items():
        por[nome] = []
        for i in range(n):
            m = medir(sessao(est))
            por[nome].append(m)
            print(f"  {nome} sessao {i + 1}: {json.dumps(m, ensure_ascii=False)}", flush=True)
    metricas = [k for k in por["A"][0] if k != "teclas"]
    tabela = {}
    for k in metricas:
        linha = {}
        for nome in ESTILOS:
            v = [s[k] for s in por[nome] if s[k] is not None]
            linha[nome] = {"media": round(st.mean(v), 3), "desvio_entre_sessoes": round(st.stdev(v), 3) if len(v) > 1 else 0}
        a, b = linha["A"], linha["B"]
        desvio = max((a["desvio_entre_sessoes"] + b["desvio_entre_sessoes"]) / 2, 1e-6)
        linha["separacao_A_B"] = round(abs(a["media"] - b["media"]) / desvio, 2)
        tabela[k] = linha
    return {"sessoes": por, "tabela": tabela,
            "estilos": {k: (v.resumo() if v else "PADRAO") for k, v in ESTILOS.items()}}


def coerencia_teste() -> dict:
    raiz = tempfile.mkdtemp(prefix="haze_ident_")
    out = {}
    casos = {"incoerente_ny": {"fuso": "America/New_York", "idioma": "en-US"},
             "coerente_sp": {"fuso": "America/Sao_Paulo", "idioma": "pt-BR"}}
    for nome, campos in casos.items():
        ident = Identidade.criar(nome, raiz=raiz, **campos)
        with Navegador(identidade=ident) as nav:
            nav.aba.ir("https://example.com/")
            out[nome] = coerencia.verificar(nav)
        print(f"  {nome}: {json.dumps(out[nome], ensure_ascii=False)}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessoes", type=int, default=3)
    ap.add_argument("--so", choices=["comportamento", "coerencia"])
    ap.add_argument("--saida")
    a = ap.parse_args()
    res = {}
    if a.so in (None, "comportamento"):
        print("== comportamento por identidade", flush=True)
        res["comportamento"] = comportamento(a.sessoes)
        print(json.dumps(res["comportamento"]["tabela"], ensure_ascii=False, indent=1))
    if a.so in (None, "coerencia"):
        print("== coerencia IP x fuso x idioma", flush=True)
        res["coerencia"] = coerencia_teste()
    if a.saida:
        os.makedirs(os.path.dirname(os.path.abspath(a.saida)), exist_ok=True)
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
