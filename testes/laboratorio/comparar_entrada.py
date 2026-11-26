"""Compara os eventos que a pagina recebe do motor (CDP) com os da entrada real do Windows (SendInput).

Faz a mesma sequencia nos dois modos - entra na pagina, clica no campo, digita, clica no botao, rola - e grava cada
evento com todas as propriedades que um detector pode ler. Depois resume as diferencas.

Uso: python testes/laboratorio/comparar_entrada.py [--so cdp|sistema] [--saida pasta]
ATENCAO: o modo sistema move o mouse e digita de verdade; nao mexa no PC durante o teste (~20 s).
"""
import argparse
import json
import os
import pathlib
import statistics
import sys
import time

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent.parent))
from hazebrowser import Navegador  # noqa: E402

PAGINA = (AQUI / "entrada.html").as_uri()
TEXTO = "Ab@ç1 é"


def ler(aba):
    return json.loads(aba.js("document.getElementById('log').textContent") or "{}")


def limpar(aba):
    aba.js("window.postMessage('limpar', '*')")
    time.sleep(0.3)


def sequencia(aba):
    aba.mouse.mover(300, 180)
    time.sleep(0.3)
    aba.clicar("#campo")
    time.sleep(0.2)
    aba.teclado.digitar(TEXTO)
    time.sleep(0.2)
    aba.clicar("#alvo")
    time.sleep(0.2)
    aba.mouse.rolar(300)
    time.sleep(0.6)


def resumo(r: dict) -> dict:
    ev = r.get("eventos", [])
    por = {}
    for e in ev:
        por.setdefault(e["tipo"], []).append(e)
    mv = por.get("pointermove", [])
    dt = [b["t"] - a["t"] for a, b in zip(mv, mv[1:])]
    out = {
        "janela": r.get("janela"),
        "contagem": {k: len(v) for k, v in sorted(por.items())},
        "nao_confiavel": sorted({e["tipo"] for e in ev if not e["trusted"]}),
        "ordem_clique": [e["tipo"] for e in ev if e["tipo"] in (
            "pointerover", "pointerenter", "mouseover", "mouseenter", "pointerdown", "mousedown", "focus", "focusin",
            "pointerup", "mouseup", "click")][:14],
        "dsx_dsy": sorted({(e.get("dsx"), e.get("dsy")) for e in ev if "dsx" in e})[:6],
        "movement_zero": sum(1 for e in por.get("mousemove", []) if e["mx"] == 0 and e["my"] == 0),
        "sourceCapabilities": sorted({e.get("cap") for e in ev if "cap" in e}),
        "pressao": sorted({(e["tipo"], e.get("pres")) for e in ev if "pres" in e}),
        "tam_ponteiro": sorted({(e.get("w"), e.get("h")) for e in ev if "w" in e}),
        "pointerId": sorted({e.get("pid") for e in ev if "pid" in e}),
        "coalescidos": sorted({e.get("coal") for e in mv}),
        "rawupdate": len(por.get("pointerrawupdate", [])),
        "intervalo_move_ms": {"med": round(statistics.median(dt), 2), "min": round(min(dt), 2)} if dt else None,
        "teclas": [(e["tipo"], e["key"], e["code"], e["kc"], e["shift"], e["loc"]) for e in ev
                   if e["tipo"] in ("keydown", "keyup", "keypress")],
        "input": [(e["itype"], e["data"]) for e in ev if e["tipo"] == "input"],
        "roda": [(e["dy"], e["dm"], e["wdy"]) for e in por.get("wheel", [])],
        "clique": [{k: e.get(k) for k in ("tipo", "det", "bt", "bts", "pres", "cap")} for e in ev
                   if e["tipo"] in ("pointerdown", "mousedown", "pointerup", "mouseup", "click")][:10],
        "valor": (r.get("janela") or {}).get("valor"),
    }
    return out


def rodar(modo: str) -> dict:
    with Navegador(entrada=modo) as nav:
        aba = nav.aba
        aba.ir(PAGINA)
        time.sleep(0.8)
        if modo == "sistema":
            aba.trazer_para_frente()
        limpar(aba)
        sequencia(aba)
        r = ler(aba)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", choices=["cdp", "sistema"])
    ap.add_argument("--saida", default=str(AQUI / "resultados"))
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    for modo in ([a.so] if a.so else ["cdp", "sistema"]):
        r = rodar(modo)
        with open(os.path.join(a.saida, f"eventos_{modo}.json"), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        print(f"===== {modo}")
        print(json.dumps(resumo(r), ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
