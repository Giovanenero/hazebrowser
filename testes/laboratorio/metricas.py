"""Metricas de comportamento no estilo dos coletores (fingerprint-scan/Castle): ponteiro amostrado por quadro (~60 Hz),
linearidade por trecho, pausas, vetores repetidos, amostras paradas, distancia do clique ao centro, tempos de tecla.

Uso: python metricas.py eventos_cdp.json [eventos_sistema.json ...]
"""
import json
import math
import statistics
import sys


def amostrar_por_quadro(moves, quadro_ms=16.67):
    """Ultima posicao em cada quadro (o coletor usa requestAnimationFrame), coordenada arredondada."""
    out, ultimo_q = [], None
    for e in moves:
        q = int(e["t"] // quadro_ms)
        p = (round(e["cx"]), round(e["cy"]), e["t"])
        if q == ultimo_q:
            out[-1] = p
        else:
            out.append(p)
            ultimo_q = q
    return out


def trechos(amostras, pausa_ms=120):
    seg, atual = [], [amostras[0]] if amostras else []
    for a, b in zip(amostras, amostras[1:]):
        if b[2] - a[2] > pausa_ms:
            seg.append(atual)
            atual = [b]
        else:
            atual.append(b)
    if atual:
        seg.append(atual)
    return seg


def metricas(eventos):
    moves = [e for e in eventos if e["tipo"] == "pointermove"]
    am = amostrar_por_quadro(moves)
    vet = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(am, am[1:])]
    parados = sum(1 for v in vet if v == (0, 0))
    repetidos = sum(1 for v1, v2 in zip(vet, vet[1:]) if v1 == v2)
    lin = []
    for s in trechos(am):
        if len(s) < 4:
            continue
        caminho = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(s, s[1:]))
        reta = math.hypot(s[-1][0] - s[0][0], s[-1][1] - s[0][1])
        if caminho > 30:
            lin.append(reta / caminho)
    vel = [math.hypot(b[0] - a[0], b[1] - a[1]) / max(b[2] - a[2], 1) * 1000 for a, b in zip(am, am[1:])]
    desce = {}
    dwell = []
    for e in eventos:
        if e["tipo"] == "keydown":
            desce[e["code"]] = e["t"]
        elif e["tipo"] == "keyup" and e["code"] in desce:
            dwell.append(e["t"] - desce.pop(e["code"]))
    kd = [e["t"] for e in eventos if e["tipo"] == "keydown" and e["key"] not in ("Shift", "Dead")]
    iki = [b - a for a, b in zip(kd, kd[1:])]
    return {
        "amostras": len(am), "trechos": len(trechos(am)) if am else 0,
        "linearidade_media": round(statistics.mean(lin), 3) if lin else None,
        "linearidades": [round(x, 3) for x in lin],
        "parados_%": round(100 * parados / max(len(vet), 1), 1),
        "vetores_repetidos_%": round(100 * repetidos / max(len(vet) - 1, 1), 1),
        "vel_mediana_px_s": round(statistics.median(vel)) if vel else None,
        "vel_max_px_s": round(max(vel)) if vel else None,
        "tecla_apertada_ms": {"min": round(min(dwell), 1), "med": round(statistics.median(dwell), 1),
                              "max": round(max(dwell), 1)} if dwell else None,
        "entre_teclas_ms": {"min": round(min(iki), 1), "med": round(statistics.median(iki), 1)} if iki else None,
    }


if __name__ == "__main__":
    for arq in sys.argv[1:]:
        ev = json.load(open(arq, encoding="utf-8"))["eventos"]
        print(arq)
        print(json.dumps(metricas(ev), ensure_ascii=False, indent=1))
