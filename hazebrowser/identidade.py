"""Identidade: tudo o que pode variar DE VERDADE entre sessoes, guardado para ser sempre o mesmo.

Nada aqui falsifica o navegador. Cada item e real:
- perfil persistente (cookies, localStorage, historico) numa pasta propria;
- proxy fixo (o IP de saida);
- idioma (--lang) e fuso horario (TZ do processo), que devem bater com o pais do IP (ver coerencia.py);
- tamanho e posicao da janela (janela real, nao emulacao);
- navegador (Chrome ou Edge, cada um com a propria marca);
- estilo de mexer o mouse e digitar (humano.Estilo.sortear(semente)): o jeito de UMA pessoa, igual em toda sessao
  desta identidade e diferente das outras.

O que NAO muda entre identidades na mesma maquina: canvas, WebGL (a placa de video), audio, fontes, nucleos,
memoria. Isso e o hardware real; site que liga contas pelo hash do hardware ve a mesma maquina.

Uso:
    ident = Identidade.carregar_ou_criar("cliente_07", proxy="env:PROXY_07", idioma="pt-BR",
                                         fuso="America/Sao_Paulo")
    with Navegador(identidade=ident) as nav:
        ...

Proxy com senha: prefira "env:NOME_DA_VARIAVEL" (o JSON guarda so o nome; a senha fica no .env/ambiente).
"""
from __future__ import annotations

import json
import logging
import os
import random
import time
from dataclasses import asdict, dataclass, field, fields

from . import humano

log = logging.getLogger("hazebrowser")

ARQUIVO = "identidade.json"


def raiz_padrao() -> str:
    """Pasta onde ficam as identidades: HAZE_IDENTIDADES ou ~/.hazebrowser/identidades."""
    return os.environ.get("HAZE_IDENTIDADES") or os.path.join(os.path.expanduser("~"), ".hazebrowser", "identidades")


def area_da_tela() -> tuple[int, int]:
    """Area util do monitor principal (sem a barra de tarefas), em pixels logicos. Fora do Windows: 1920x1040."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):   # SPI_GETWORKAREA
            return r.right - r.left, r.bottom - r.top
    except Exception:                                                               # noqa: BLE001
        pass
    return 1920, 1040


def sortear_janela(r: random.Random, tela: tuple[int, int] | None = None) -> tuple[int, int]:
    """Tamanho de janela plausivel para a tela: entre ~60% e a tela toda (muita gente usa maximizada)."""
    tw, th = tela or area_da_tela()
    if r.random() < 0.35:                                   # "maximizada": ocupa a area util
        return tw, th
    w = int(min(max(tw * r.uniform(0.62, 0.95), 1024), tw))
    h = int(min(max(th * r.uniform(0.78, 0.98), 700), th))
    return w, h


@dataclass
class Identidade:
    nome: str
    raiz: str = field(default_factory=raiz_padrao)
    navegador: str = "auto"                     # 'auto' | 'chrome' | 'edge'
    proxy: str | None = None                    # como em Navegador(proxy=...), ou "env:VARIAVEL"
    idioma: str | None = None                   # ex.: 'pt-BR'
    fuso: str | None = None                     # ex.: 'America/Sao_Paulo'
    janela: tuple[int, int] | None = None
    posicao: tuple[int, int] | None = None
    semente: int = 0
    criada_em: str = ""

    # ---------------------------------------------------------------- caminhos
    @property
    def pasta(self) -> str:
        return os.path.join(self.raiz, self.nome)

    @property
    def pasta_perfil(self) -> str:
        return os.path.join(self.pasta, "perfil")

    @property
    def arquivo(self) -> str:
        return os.path.join(self.pasta, ARQUIVO)

    # ---------------------------------------------------------------- derivados
    @property
    def estilo(self) -> humano.Estilo:
        return humano.Estilo.sortear(self.semente)

    def proxy_resolvido(self) -> str | None:
        """O proxy de verdade: 'env:PROXY_07' vira o valor da variavel de ambiente."""
        if self.proxy and self.proxy.startswith("env:"):
            v = os.environ.get(self.proxy[4:])
            if not v:
                raise KeyError(f"identidade {self.nome}: variavel de ambiente {self.proxy[4:]} (proxy) nao definida")
            return v
        return self.proxy

    # ---------------------------------------------------------------- persistencia
    def salvar(self) -> "Identidade":
        os.makedirs(self.pasta, exist_ok=True)
        dados = {k: v for k, v in asdict(self).items() if k != "raiz"}
        p = self.proxy or ""
        if p and not p.startswith("env:") and ("@" in p or p.count(":") >= 3):      # tem usuario/senha
            log.warning("identidade %s: o proxy com senha fica em texto no %s; prefira proxy='env:VARIAVEL'",
                        self.nome, self.arquivo)
        with open(self.arquivo, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        return self

    @classmethod
    def carregar(cls, nome: str, raiz: str | None = None) -> "Identidade":
        raiz = raiz or raiz_padrao()
        with open(os.path.join(raiz, nome, ARQUIVO), encoding="utf-8") as f:
            dados = json.load(f)
        validos = {f.name for f in fields(cls)}
        dados = {k: v for k, v in dados.items() if k in validos}
        for k in ("janela", "posicao"):
            if dados.get(k) is not None:
                dados[k] = tuple(dados[k])
        return cls(raiz=raiz, **dados)

    @classmethod
    def criar(cls, nome: str, raiz: str | None = None, **campos) -> "Identidade":
        """Nova identidade. O que nao for passado e sorteado uma vez (semente, janela) e fica salvo."""
        raiz = raiz or raiz_padrao()
        if os.path.exists(os.path.join(raiz, nome, ARQUIVO)):
            raise FileExistsError(f"identidade {nome!r} ja existe em {raiz}")
        r = random.Random()
        campos.setdefault("semente", r.randrange(1, 2 ** 31))
        if campos.get("janela") is None:
            campos["janela"] = sortear_janela(r)
        ident = cls(nome=nome, raiz=raiz, criada_em=time.strftime("%Y-%m-%d %H:%M:%S"), **campos)
        return ident.salvar()

    @classmethod
    def carregar_ou_criar(cls, nome: str, raiz: str | None = None, **campos) -> "Identidade":
        """Carrega se existir; senao cria. Campos passados que mudaram (ex.: proxy novo) sao atualizados e salvos;
        semente e janela de uma identidade existente nunca mudam por aqui (sao o 'jeito' dela)."""
        raiz = raiz or raiz_padrao()
        if not os.path.exists(os.path.join(raiz, nome, ARQUIVO)):
            return cls.criar(nome, raiz, **campos)
        ident = cls.carregar(nome, raiz)
        mudou = False
        for k, v in campos.items():
            if k in ("semente", "janela", "criada_em", "nome", "raiz") or v is None:
                continue
            if getattr(ident, k) != v:
                log.info("identidade %s: %s %r -> %r", nome, k, getattr(ident, k), v)
                setattr(ident, k, v)
                mudou = True
        return ident.salvar() if mudou else ident

    @classmethod
    def listar(cls, raiz: str | None = None) -> list[str]:
        raiz = raiz or raiz_padrao()
        if not os.path.isdir(raiz):
            return []
        return sorted(n for n in os.listdir(raiz) if os.path.exists(os.path.join(raiz, n, ARQUIVO)))
