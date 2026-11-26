"""Modelos de movimento e digitacao humanos. So geram PLANOS (pontos e tempos); quem executa e a saida
(CDP ou sistema operacional), em nucleo.py.

Mouse: submovimentos com perfil de velocidade de jerk minimo (rapido no meio, devagar nas pontas), curvatura
aleatoria, tremor fino, ultrapassagem e correcao em movimentos longos, duracao pela lei de Fitts e amostragem na
cadencia de um mouse comum (~125 Hz, com variacao).

Teclado: intervalo entre teclas log-normal, tempo de tecla apertada log-normal, sobreposicao (aperta a proxima antes
de soltar a anterior), Shift segurado antes da letra e solto depois, pausas maiores em espaco/pontuacao e pausas
raras de "pensar".
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .teclado import Golpe


# ============================================================================ mouse
def _jerk_minimo(t: float) -> float:
    return 10 * t ** 3 - 15 * t ** 4 + 6 * t ** 5


def _perfil_assimetrico(t: float, pico: float) -> float:
    """Progresso (0..1) com o pico de velocidade em `pico` (~0,4 do tempo): acelera rapido e freia devagar, como a
    mao (o jerk minimo puro e simetrico, perfeito demais). Distorce o tempo e aplica o jerk minimo."""
    # mapeia t para que t=pico caia em 0,5 do jerk minimo (onde a velocidade e maxima)
    if t <= pico:
        u = 0.5 * (t / pico)
    else:
        u = 0.5 + 0.5 * ((t - pico) / (1 - pico))
    return _jerk_minimo(u)


class _Tremor:
    """Ruido suave (passa-baixa) no lugar de ruido branco: a mao treme devagar, nao pula de pixel em pixel."""

    def __init__(self, amp: float):
        self.amp = amp
        self.x = self.y = 0.0

    def passo(self, escala: float) -> tuple[float, float]:
        a = 0.82
        self.x = a * self.x + (1 - a) * random.gauss(0, self.amp * 3)
        self.y = a * self.y + (1 - a) * random.gauss(0, self.amp * 3)
        return self.x * escala, self.y * escala


def _bezier(p0, c1, c2, p1, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
            u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1])


def _submovimento(x0, y0, x1, y1, dur, curva=0.18):
    d = math.hypot(x1 - x0, y1 - y0)
    if d < 0.5:
        return []
    nx, ny = -(y1 - y0) / d, (x1 - x0) / d
    lado = random.choice((-1, 1))
    k1 = lado * random.uniform(0.02, curva) * d
    k2 = lado * random.uniform(0.0, curva * 0.6) * d
    c1 = (x0 + (x1 - x0) * random.uniform(0.2, 0.4) + nx * k1, y0 + (y1 - y0) * random.uniform(0.2, 0.4) + ny * k1)
    c2 = (x0 + (x1 - x0) * random.uniform(0.6, 0.8) + nx * k2, y0 + (y1 - y0) * random.uniform(0.6, 0.8) + ny * k2)
    pontos = []
    t_ms = 0.0
    pico = random.uniform(0.33, 0.47)
    tremor = _Tremor(random.uniform(0.5, 1.1))
    while t_ms < dur:
        # mouse de 125 Hz visto pelo Chrome: mediana medida 9,4 ms (laboratorio, entrada real do Windows)
        passo = min(max(random.gauss(9.3, 1.8), 3.0), 16.0)
        t_ms += passo
        f = min(t_ms / dur, 1.0)
        x, y = _bezier((x0, y0), c1, c2, (x1, y1), _perfil_assimetrico(f, pico))
        if f < 1.0:                                          # tremor da mao, some na chegada
            tx, ty = tremor.passo(math.sin(math.pi * f) ** 0.5)
            x += tx
            y += ty
        pontos.append((x, y, passo))
    return pontos


def trajetoria(x0: float, y0: float, x1: float, y1: float, largura_alvo: float = 40,
               sem_pressa: bool = False) -> list[tuple[float, float, float]]:
    """Lista de (x, y, espera_ms) do ponto atual ate (x1, y1). Pontos em pixel do conteudo (pode ter fracao).
    sem_pressa: movimento sem alvo (ler a pagina): mais lento e mais curvo que a lei de Fitts preve para mirar."""
    d = math.hypot(x1 - x0, y1 - y0)
    if d < 1:
        return []
    # Fitts: MT = a + b*log2(D/W + 1); a, b de experimentos com mouse (~100 ms, ~120 ms/bit), com variacao individual
    dur = (random.uniform(80, 130) + random.uniform(100, 150) * math.log2(d / max(largura_alvo, 8) + 1))
    if sem_pressa:
        dur *= random.uniform(1.6, 2.4)
    dur = min(max(dur, 120), 2200)
    curva = 0.32 if sem_pressa else 0.18
    pontos: list[tuple[float, float, float]] = []
    if d > 250 and random.random() < 0.35:
        # ultrapassa o alvo um pouco e corrige (comum em movimentos longos)
        ang = math.atan2(y1 - y0, x1 - x0) + random.gauss(0, 0.15)
        ex = random.uniform(0.03, 0.08) * d
        ox, oy = x1 + math.cos(ang) * ex, y1 + math.sin(ang) * ex
        pontos += _submovimento(x0, y0, ox, oy, dur * 0.82, curva)
        pontos.append((ox, oy, random.uniform(30, 90)))      # para um instante
        pontos += _submovimento(ox, oy, x1, y1, random.uniform(110, 220), curva=0.05)
    else:
        # chega em 1 submovimento principal + 1 correcao pequena (as vezes nenhuma)
        if d > 60 and random.random() < 0.6:
            fx = x1 + random.gauss(0, max(2.0, largura_alvo * 0.08))
            fy = y1 + random.gauss(0, 2.0)
            pontos += _submovimento(x0, y0, fx, fy, dur * 0.9, curva)
            pontos += _submovimento(fx, fy, x1, y1, random.uniform(60, 140), curva=0.04)
        else:
            pontos += _submovimento(x0, y0, x1, y1, dur, curva)
    if pontos:
        pontos[-1] = (x1, y1, pontos[-1][2])
    return pontos


def ponto_no_alvo(c: dict) -> tuple[float, float]:
    """Ponto no miolo do elemento: concentrado no centro, levemente a esquerda em campos de texto largos."""
    fx = min(max(random.gauss(0.5, 0.13), 0.2), 0.8)
    fy = min(max(random.gauss(0.5, 0.12), 0.28), 0.72)
    if c["w"] > 4 * c["h"]:                                  # campo largo: pessoas clicam mais perto do comeco
        fx = min(max(random.gauss(0.35, 0.15), 0.08), 0.85)
    return c["x"] + c["w"] * fx, c["y"] + c["h"] * fy


def espera_antes_clique() -> float:
    return random.lognormvariate(math.log(0.11), 0.35)       # ~110 ms parado em cima do alvo


def tempo_botao_apertado() -> float:
    return random.lognormvariate(math.log(0.095), 0.25)      # ~95 ms (mouse)


# ============================================================================ teclado
@dataclass
class Acao:
    t: float            # segundos desde o inicio
    tipo: str           # 'desce' | 'sobe'
    golpe: Golpe | None  # None = Shift
    shift: bool         # estado do Shift no momento


def plano_digitacao(golpes_por_char: list[list[Golpe]], ritmo: float = 1.0) -> list[Acao]:
    """Linha do tempo de apertos e solturas. ritmo<1 = mais rapido."""
    acoes: list[Acao] = []
    t = 0.0
    shift_ate = -1.0            # Shift segurado ate este instante (ou -1)
    ultimo_sobe = 0.0
    anterior = ""
    for golpes in golpes_por_char:
        for g in golpes:
            # intervalo entre apertos (digitador comum: mediana ~150-190 ms)
            iki = random.lognormvariate(math.log(0.165 * ritmo), 0.38)
            if anterior in (" ", ".", ",", "@", "-", "_") or g.key in (" ",):
                iki *= random.uniform(1.15, 1.6)
            if g.morta:
                iki *= random.uniform(1.0, 1.3)
            if random.random() < 0.03:
                iki += random.uniform(0.3, 0.9)             # pausa de pensar/olhar o papel
            inicio = t + iki if acoes else t
            hold = random.lognormvariate(math.log(0.085), 0.25)
            if g.shift:
                if shift_ate < 0:                            # aperta o Shift um pouco antes
                    ts = max(inicio - random.uniform(0.05, 0.14), ultimo_sobe + 0.01, 0)
                    acoes.append(Acao(ts, "desce", None, True))
                    inicio = max(inicio, ts + random.uniform(0.04, 0.09))
                shift_ate = inicio + hold + random.uniform(0.03, 0.10)
            elif shift_ate >= 0:
                fim_shift = min(shift_ate, inicio - 0.01)
                acoes.append(Acao(max(fim_shift, acoes[-1].t + 0.005), "sobe", None, False))
                shift_ate = -1.0
            acoes.append(Acao(inicio, "desce", g, g.shift))
            sobe = inicio + hold
            acoes.append(Acao(sobe, "sobe", g, g.shift))
            ultimo_sobe = sobe
            t = inicio
            anterior = g.texto or anterior
    if shift_ate >= 0:
        acoes.append(Acao(max(shift_ate, acoes[-1].t + 0.01), "sobe", None, False))
    return _estado_shift(acoes)


def plano_rapido(golpes_por_char: list[list[Golpe]]) -> list[Acao]:
    """Digitacao sem pausas: aperta e solta cada tecla em sequencia (t=0 em tudo; quem executa nao espera).
    Continua sendo tecla de verdade (keydown/keypress/keyup), entao mascara de campo funciona; so perde o ritmo
    humano, que alguns antibots medem."""
    acoes: list[Acao] = []
    shift = False
    for golpes in golpes_por_char:
        for g in golpes:
            if g.shift and not shift:
                acoes.append(Acao(0.0, "desce", None, True))
                shift = True
            elif not g.shift and shift:
                acoes.append(Acao(0.0, "sobe", None, False))
                shift = False
            acoes.append(Acao(0.0, "desce", g, shift))
            acoes.append(Acao(0.0, "sobe", g, shift))
    if shift:
        acoes.append(Acao(0.0, "sobe", None, False))
    return acoes


def _estado_shift(acoes: list[Acao]) -> list[Acao]:
    acoes.sort(key=lambda a: a.t)
    # o estado do Shift em cada acao e o real no instante (depois de ordenar)
    seg = False
    for a in acoes:
        if a.golpe is None:
            seg = a.tipo == "desce"
        a.shift = seg if a.golpe is not None else a.shift
    return acoes
