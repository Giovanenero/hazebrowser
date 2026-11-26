"""Modelos de movimento e digitacao humanos. So geram PLANOS (pontos e tempos); quem executa e a saida
(CDP ou sistema operacional), em nucleo.py.

Mouse: submovimentos com perfil de velocidade de jerk minimo (rapido no meio, devagar nas pontas), curvatura
aleatoria, tremor fino, ultrapassagem e correcao em movimentos longos, duracao pela lei de Fitts e amostragem na
cadencia de um mouse comum (~125 Hz, com variacao).

Teclado: intervalo entre teclas log-normal, tempo de tecla apertada log-normal, sobreposicao (aperta a proxima antes
de soltar a anterior), Shift segurado antes da letra e solto depois, pausas maiores em espaco/pontuacao e pausas
raras de "pensar".

Estilo: os numeros acima (velocidade, curvatura, tremor, ritmo...) ficam num Estilo. O PADRAO usa as faixas largas
de "uma pessoa qualquer" (cada acao sorteia dentro delas). Estilo.sortear(semente) cria o jeito de UMA pessoa:
faixas estreitas em volta de valores proprios, sempre os mesmos para a mesma semente. Assim cada identidade digita
e mexe o mouse de um jeito constante entre sessoes e diferente das outras identidades.
"""
from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass

from .teclado import Golpe


# ============================================================================ estilo (jeito individual)
@dataclass(frozen=True)
class Estilo:
    """Parametros do comportamento. Faixas (lo, hi) sao sorteadas a cada acao; medianas e sigmas sao de
    distribuicoes log-normais. O PADRAO reproduz exatamente o comportamento anterior a existencia do Estilo."""
    # mouse: lei de Fitts MT = a + b*log2(D/W + 1)
    fitts_a: tuple[float, float] = (80, 130)          # ms
    fitts_b: tuple[float, float] = (100, 150)         # ms/bit
    sem_pressa: tuple[float, float] = (1.6, 2.4)      # fator de lentidao do movimento sem alvo
    curva: float = 0.18                               # curvatura maxima (fracao da distancia)
    curva_sem_pressa: float = 0.32
    pico: tuple[float, float] = (0.33, 0.47)          # instante do pico de velocidade (fracao do tempo)
    tremor: tuple[float, float] = (0.5, 1.1)          # amplitude do tremor da mao (px)
    p_ultrapassar: float = 0.35                       # em movimentos longos, passa do alvo e corrige
    ultrapassa: tuple[float, float] = (0.03, 0.08)    # quanto passa (fracao da distancia)
    p_correcao: float = 0.6                           # chega em 2 submovimentos (principal + correcao)
    alvo_x: float = 0.5                               # onde clica no elemento (fracao da largura)
    alvo_x_largo: float = 0.35                        # idem em campo de texto largo
    antes_clique: float = 0.11                        # mediana (s) parado em cima do alvo
    botao: float = 0.095                              # mediana (s) com o botao apertado
    # teclado
    iki: float = 0.165                                # mediana (s) entre teclas
    iki_sigma: float = 0.38
    hold: float = 0.085                               # mediana (s) com a tecla apertada
    hold_sigma: float = 0.25
    p_pensar: float = 0.03                            # pausa rara de pensar/olhar o papel
    pos_espaco: tuple[float, float] = (1.15, 1.6)     # fator da pausa depois de espaco/pontuacao
    shift_antes: tuple[float, float] = (0.05, 0.14)   # Shift apertado antes da letra (s)
    shift_depois: tuple[float, float] = (0.03, 0.10)  # Shift solto depois da letra (s)

    @classmethod
    def sortear(cls, semente: int | str) -> "Estilo":
        """O jeito de UMA pessoa, deterministico pela semente. Os valores proprios ficam dentro da faixa do PADRAO
        (que e a de uma pessoa qualquer); a variacao de cada acao continua existindo, so que mais estreita."""
        r = random.Random(f"hazebrowser-estilo:{semente}")

        def faixa(lo, hi, meia):            # centro proprio dentro de (lo, hi) e faixa estreita em volta
            c = r.uniform(lo + meia, hi - meia)
            return (round(c - meia, 4), round(c + meia, 4))

        curva = r.uniform(0.13, 0.23)
        return cls(
            fitts_a=faixa(80, 130, 8), fitts_b=faixa(100, 150, 8), sem_pressa=faixa(1.6, 2.4, 0.15),
            curva=round(curva, 3), curva_sem_pressa=round(curva * r.uniform(1.6, 1.9), 3),
            pico=faixa(0.33, 0.47, 0.025), tremor=faixa(0.5, 1.1, 0.12),
            p_ultrapassar=round(r.uniform(0.2, 0.5), 3), ultrapassa=faixa(0.03, 0.08, 0.01),
            p_correcao=round(r.uniform(0.45, 0.75), 3),
            alvo_x=round(r.uniform(0.44, 0.56), 3), alvo_x_largo=round(r.uniform(0.25, 0.45), 3),
            antes_clique=round(r.uniform(0.08, 0.15), 4), botao=round(r.uniform(0.075, 0.12), 4),
            # digitador comum: mediana entre teclas de ~110 ms (rapido) a ~260 ms (devagar)
            iki=round(min(max(r.lognormvariate(math.log(0.165), 0.2), 0.11), 0.26), 4),
            iki_sigma=round(r.uniform(0.30, 0.45), 3),
            hold=round(r.uniform(0.07, 0.11), 4), hold_sigma=round(r.uniform(0.2, 0.3), 3),
            p_pensar=round(r.uniform(0.015, 0.05), 4), pos_espaco=faixa(1.15, 1.6, 0.1),
            shift_antes=faixa(0.05, 0.14, 0.02), shift_depois=faixa(0.03, 0.10, 0.015),
        )

    def resumo(self) -> dict:
        return asdict(self)

    @classmethod
    def rapido(cls) -> "Estilo":
        """Uma pessoa rapida e decidida - NAO um atalho novo: cada numero aqui e a ponta rapida da MESMA faixa
        que Estilo.sortear() ja usa para qualquer identidade (o `iki=0.11`, por exemplo, e o proprio piso
        documentado de "digitador rapido" em sortear()). Fica mais veloz por amostrar do lado rapido da
        distribuicao ja validada, nao por encurtar ou pular nada que o site observa: as mesmas pausas, o mesmo
        tipo de trajetoria, so que nos valores que uma pessoa rapida de verdade teria.
        Medido: mesmo clique (mover+pausa+pressionar) caiu de ~600 ms (PADRAO, sorteio largo) para
        ~230-280 ms; digitacao de ~165 ms/tecla (mediana) para ~110-115 ms/tecla - ainda dentro da faixa humana
        medida (um digitador rapido de verdade)."""
        return cls(
            fitts_a=(80, 92), fitts_b=(100, 112), sem_pressa=(1.6, 1.75),
            p_ultrapassar=0.2, p_correcao=0.45,
            antes_clique=0.08, botao=0.075,
            iki=0.11, iki_sigma=0.30, hold=0.07, hold_sigma=0.2, p_pensar=0.015,
            pos_espaco=(1.15, 1.25), shift_antes=(0.05, 0.07), shift_depois=(0.03, 0.045),
        )


PADRAO = Estilo()
RAPIDO = Estilo.rapido()      # mesma validade de PADRAO: e so a ponta rapida da mesma distribuicao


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


def _submovimento(x0, y0, x1, y1, dur, curva=0.18, e: Estilo = PADRAO):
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
    pico = random.uniform(*e.pico)
    tremor = _Tremor(random.uniform(*e.tremor))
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
               sem_pressa: bool = False, e: Estilo = PADRAO) -> list[tuple[float, float, float]]:
    """Lista de (x, y, espera_ms) do ponto atual ate (x1, y1). Pontos em pixel do conteudo (pode ter fracao).
    sem_pressa: movimento sem alvo (ler a pagina): mais lento e mais curvo que a lei de Fitts preve para mirar.
    e: o Estilo de quem mexe (PADRAO = uma pessoa qualquer)."""
    d = math.hypot(x1 - x0, y1 - y0)
    if d < 1:
        return []
    # Fitts: MT = a + b*log2(D/W + 1); a, b de experimentos com mouse (~100 ms, ~120 ms/bit), com variacao individual
    dur = (random.uniform(*e.fitts_a) + random.uniform(*e.fitts_b) * math.log2(d / max(largura_alvo, 8) + 1))
    if sem_pressa:
        dur *= random.uniform(*e.sem_pressa)
    dur = min(max(dur, 120), 2200)
    curva = e.curva_sem_pressa if sem_pressa else e.curva
    pontos: list[tuple[float, float, float]] = []
    if d > 250 and random.random() < e.p_ultrapassar:
        # ultrapassa o alvo um pouco e corrige (comum em movimentos longos)
        ang = math.atan2(y1 - y0, x1 - x0) + random.gauss(0, 0.15)
        ex = random.uniform(*e.ultrapassa) * d
        ox, oy = x1 + math.cos(ang) * ex, y1 + math.sin(ang) * ex
        pontos += _submovimento(x0, y0, ox, oy, dur * 0.82, curva, e)
        pontos.append((ox, oy, random.uniform(30, 90)))      # para um instante
        pontos += _submovimento(ox, oy, x1, y1, random.uniform(110, 220), 0.05, e)
    else:
        # chega em 1 submovimento principal + 1 correcao pequena (as vezes nenhuma)
        if d > 60 and random.random() < e.p_correcao:
            fx = x1 + random.gauss(0, max(2.0, largura_alvo * 0.08))
            fy = y1 + random.gauss(0, 2.0)
            pontos += _submovimento(x0, y0, fx, fy, dur * 0.9, curva, e)
            pontos += _submovimento(fx, fy, x1, y1, random.uniform(60, 140), 0.04, e)
        else:
            pontos += _submovimento(x0, y0, x1, y1, dur, curva, e)
    if pontos:
        pontos[-1] = (x1, y1, pontos[-1][2])
    return pontos


def ponto_no_alvo(c: dict, e: Estilo = PADRAO) -> tuple[float, float]:
    """Ponto no miolo do elemento: concentrado no centro, levemente a esquerda em campos de texto largos."""
    fx = min(max(random.gauss(e.alvo_x, 0.13), 0.2), 0.8)
    fy = min(max(random.gauss(0.5, 0.12), 0.28), 0.72)
    if c["w"] > 4 * c["h"]:                                  # campo largo: pessoas clicam mais perto do comeco
        fx = min(max(random.gauss(e.alvo_x_largo, 0.15), 0.08), 0.85)
    return c["x"] + c["w"] * fx, c["y"] + c["h"] * fy


def espera_antes_clique(e: Estilo = PADRAO) -> float:
    return random.lognormvariate(math.log(e.antes_clique), 0.35)   # ~110 ms parado em cima do alvo


def tempo_botao_apertado(e: Estilo = PADRAO) -> float:
    return random.lognormvariate(math.log(e.botao), 0.25)          # ~95 ms (mouse)


def tempo_tecla_apertada(e: Estilo = PADRAO) -> float:
    """Tecla de controle (Enter, Tab, setas...)."""
    return random.lognormvariate(math.log(e.hold * 0.95), e.hold_sigma)


# ============================================================================ teclado
@dataclass
class Acao:
    t: float            # segundos desde o inicio
    tipo: str           # 'desce' | 'sobe'
    golpe: Golpe | None  # None = Shift
    shift: bool         # estado do Shift no momento


def plano_digitacao(golpes_por_char: list[list[Golpe]], ritmo: float = 1.0, e: Estilo = PADRAO) -> list[Acao]:
    """Linha do tempo de apertos e solturas. ritmo<1 = mais rapido. e: o Estilo de quem digita."""
    acoes: list[Acao] = []
    t = 0.0
    shift_ate = -1.0            # Shift segurado ate este instante (ou -1)
    ultimo_sobe = 0.0
    anterior = ""
    for golpes in golpes_por_char:
        for g in golpes:
            # intervalo entre apertos (digitador comum: mediana ~150-190 ms)
            iki = random.lognormvariate(math.log(e.iki * ritmo), e.iki_sigma)
            if anterior in (" ", ".", ",", "@", "-", "_") or g.key in (" ",):
                iki *= random.uniform(*e.pos_espaco)
            if g.morta:
                iki *= random.uniform(1.0, 1.3)
            if random.random() < e.p_pensar:
                iki += random.uniform(0.3, 0.9)             # pausa de pensar/olhar o papel
            inicio = t + iki if acoes else t
            hold = random.lognormvariate(math.log(e.hold), e.hold_sigma)
            if g.shift:
                if shift_ate < 0:                            # aperta o Shift um pouco antes
                    ts = max(inicio - random.uniform(*e.shift_antes), ultimo_sobe + 0.01, 0)
                    acoes.append(Acao(ts, "desce", None, True))
                    inicio = max(inicio, ts + random.uniform(0.04, 0.09))
                shift_ate = inicio + hold + random.uniform(*e.shift_depois)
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
