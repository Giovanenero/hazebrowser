"""Webdriver proprio sobre o Chrome instalado, falando CDP direto.

Regras de projeto (cada uma medida; ver docs/anti-deteccao.md):
- NUNCA chama Runtime.enable (e o que o detector usa para ver o CDP).
- JavaScript so roda em MUNDO ISOLADO (Page.createIsolatedWorld): a pagina nao ve variaveis nem funcoes nossas.
  Excecao explicita e documentada: Aba.js_pagina (le uma global da pagina; use so depois da parte sensivel).
- Nada de emulacao de viewport, idioma ou user-agent: janela real, Chrome real. Unica emulacao opcional: o fuso
  (fuso=), porque a variavel TZ nao funciona no Windows; medida sem alerta nos detectores (docs/identidades.md).
- Clique e teclado com comportamento humano (humano.py), por uma de duas saidas:
    entrada="cdp"     -> Input.* do CDP (isTrusted=true; varias sessoes em paralelo)
    entrada="sistema" -> SendInput do Windows (cursor e teclado reais; 1 sessao por vez, janela na frente)
- Teclado no layout real do Windows (teclado.py): o code de cada tecla bate com o navigator.keyboard do site.
- Iframes de outra origem (reCAPTCHA, Turnstile) viram sessoes proprias (auto-attach) e sao acessiveis como os demais.
- Elementos em shadow DOM fechado sao alcancados pelo dominio DOM (pierce), sem tocar no JavaScript da pagina.
"""
from __future__ import annotations

import base64
import itertools
import json
import logging
import math
import os
import queue
import random
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from dataclasses import dataclass, field

import websocket

from . import humano, proxy_local
from .teclado import Golpe, Layout

log = logging.getLogger("hazebrowser")

CHROME_PADRAO = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]
EDGE_PADRAO = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
NAVEGADORES = {"chrome": CHROME_PADRAO, "edge": EDGE_PADRAO}


def achar_executavel(navegador: str = "auto") -> str | None:
    """Caminho do navegador instalado. 'auto': Chrome e, se nao houver, Edge (que vem em todo Windows)."""
    ordem = ["chrome", "edge"] if navegador == "auto" else [navegador]
    for nome in ordem:
        if nome not in NAVEGADORES:
            raise ValueError(f"navegador deve ser 'auto', 'chrome' ou 'edge', veio {navegador!r}")
        achado = next((c for c in NAVEGADORES[nome] if os.path.exists(c)), None)
        if achado:
            return achado
    return None


GRUPO = "motor"      # objectGroup dos objetos que pegamos no mundo isolado (liberados em lote)


class ErroCDP(Exception):
    pass


class Tempo(Exception):
    """Esgotou o tempo esperando algo."""


# ============================================================================ conexao
class Conexao:
    """Um websocket com o navegador; sessoes 'flatten' multiplexadas pelo sessionId."""

    def __init__(self, ws_url: str):
        self.ws = websocket.create_connection(ws_url, suppress_origin=True, enable_multithread=True)
        self._ids = itertools.count(1)
        self._pendentes: dict[int, list] = {}
        self._ouvintes: dict[str, list] = {}
        self._trava = threading.Lock()
        self.vivo = True
        # eventos vao para outra thread: um ouvinte que chama chamar() (ex.: _ao_anexar -> setAutoAttach no iframe)
        # rodando na thread leitora travava a leitura das respostas ate o timeout. Medido: toda pagina com
        # iframe de outra origem (um Cloudflare Turnstile, uma pagina de deteccao) parava 30 s; Turnstile ia de ~4 s para ~33 s.
        self._eventos: queue.Queue = queue.Queue()
        threading.Thread(target=self._ler, daemon=True, name="cdp-leitor").start()
        threading.Thread(target=self._despachar, daemon=True, name="cdp-eventos").start()

    def _ler(self):
        while self.vivo:
            try:
                msg = json.loads(self.ws.recv())
            except Exception:                                   # noqa: BLE001
                self.vivo = False
                for ev in list(self._pendentes.values()):
                    ev[1] = {"error": {"message": "conexao fechada"}}
                    ev[0].set()
                self._eventos.put(None)
                return
            if "id" in msg:
                p = self._pendentes.pop(msg["id"], None)
                if p:
                    p[1] = msg
                    p[0].set()
            else:
                self._eventos.put(msg)

    def _despachar(self):
        while True:
            msg = self._eventos.get()
            if msg is None:
                return
            for cb in list(self._ouvintes.get(msg.get("method"), [])):
                try:
                    cb(msg.get("params", {}), msg.get("sessionId"))
                except Exception:                               # noqa: BLE001
                    log.exception("ouvinte %s falhou", msg.get("method"))

    def chamar(self, metodo: str, params: dict | None = None, sessao: str | None = None, timeout: float = 30):
        if not self.vivo:
            raise ErroCDP(f"{metodo}: conexao fechada")
        i = next(self._ids)
        ev = [threading.Event(), None]
        self._pendentes[i] = ev
        m = {"id": i, "method": metodo, "params": params or {}}
        if sessao:
            m["sessionId"] = sessao
        with self._trava:
            self.ws.send(json.dumps(m))
        if not ev[0].wait(timeout):
            self._pendentes.pop(i, None)
            raise Tempo(f"{metodo} sem resposta em {timeout}s")
        r = ev[1]
        if "error" in r:
            raise ErroCDP(f"{metodo}: {r['error'].get('message')} {r['error'].get('data', '')}".strip())
        return r.get("result", {})

    def ouvir(self, metodo: str, cb):
        self._ouvintes.setdefault(metodo, []).append(cb)

    def fechar(self):
        self.vivo = False
        try:
            self.ws.close()
        except Exception:                                   # noqa: BLE001
            pass


# ============================================================================ javascript usado no mundo isolado
# consulta que atravessa shadow DOM aberto (querySelector profundo); o fechado vai pelo dominio DOM
_QFN = """(sel, idx) => { idx = idx || 0; let n = 0;
  const busca = (raiz) => { for (const el of raiz.querySelectorAll(sel)) { if (n++ === idx) return el; }
    for (const h of raiz.querySelectorAll('*')) if (h.shadowRoot) { const r = busca(h.shadowRoot); if (r) return r; }
    return null; };
  return busca(document); }"""

_JS_CONTA = """(sel) => { let n = 0; const c = (r) => { n += r.querySelectorAll(sel).length;
  for (const h of r.querySelectorAll('*')) if (h.shadowRoot) c(h.shadowRoot); }; c(document); return n; }"""

# executado com `this` = elemento
_FN_CAIXA = """function(rolar) { const e = this;
  if (rolar) { const r0 = e.getBoundingClientRect();
    if (r0.top < 0 || r0.bottom > innerHeight || r0.left < 0 || r0.right > innerWidth)
      e.scrollIntoView({block: 'center', inline: 'center'}); }
  const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  const visivel = r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0;
  let coberto = null;
  if (visivel) { const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const topo = (e.getRootNode().elementFromPoint || document.elementFromPoint).call(e.getRootNode(), cx, cy);
    if (topo && topo !== e && !e.contains(topo) && !(topo.shadowRoot && topo.shadowRoot.contains(e)) && !topo.contains(e))
      coberto = (topo.tagName || '') + (topo.id ? '#' + topo.id : ''); }
  return {x: r.left, y: r.top, w: r.width, h: r.height, visivel, habilitado: !e.disabled, coberto,
          tag: e.tagName, texto: (e.innerText || e.value || '').slice(0, 200)}; }"""

_FN_TEXTO = "function() { return this.innerText ?? this.textContent }"
_FN_VALOR = "function() { return this.value }"
_FN_ATRIB = "function(n) { return this.getAttribute(n) }"
_FN_FOCO = "function() { const a = this.getRootNode().activeElement || document.activeElement; return a === this }"
_FN_OPCOES = """function() { return {atual: this.selectedIndex, multiplo: this.multiple, tamanho: this.size,
  opcoes: Array.from(this.options).map(o => ({valor: o.value, texto: (o.text || '').trim(), desab: o.disabled}))} }"""


def _porta_livre() -> int:
    """Porta TCP livre entre 20000 e 60000 (nunca 0: ver nota em Navegador)."""
    for _ in range(50):
        p = random.randint(20000, 60000)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise OSError("sem porta livre")


DIGITACOES = ("humana", "rapida")


def _modo_digitacao(modo: str) -> str:
    if modo not in DIGITACOES:
        raise ValueError(f"digitacao deve ser 'humana' ou 'rapida', veio {modo!r}")
    return modo


def _estavel(f, tentativas=10):
    """Mesma caixa em duas leituras seguidas (elemento parou de se mover)."""
    a = f()
    for _ in range(tentativas):
        # Medido (Chrome/Edge 158): 0,03 s ja detecta o elemento parado tao bem quanto 0,05 s (mesma
        # cobertura numa pagina com transicao CSS de 150 ms: continua pegando a 2a ou 3a leitura); poupa
        # ~20 ms por clique SEM mudar nada que o site ve (e so o intervalo do NOSSO polling, invisivel ao CDP).
        time.sleep(0.03)
        b = f()
        if a and b and abs(a["x"] - b["x"]) < 1 and abs(a["y"] - b["y"]) < 1:
            return b
        a = b
    if not a:
        raise ErroCDP("elemento sumiu")
    return a


# ============================================================================ quadro (frame)
@dataclass
class Quadro:
    aba: "Aba"
    sessao: str            # sessao CDP que contem o frame (a da pagina ou a do iframe de outro processo)
    frame_id: str
    url: str = ""
    nome: str = ""
    pai: "Quadro | None" = None
    _ctx: int | None = field(default=None, repr=False)

    @property
    def _con(self) -> Conexao:
        return self.aba.nav.con

    # ---------------------------------------------------------------- javascript em mundo isolado
    def _contexto(self, novo=False) -> int:
        if self._ctx is None or novo:
            r = self._con.chamar("Page.createIsolatedWorld",
                                 {"frameId": self.frame_id, "worldName": self.aba.nav.mundo}, self.sessao)
            self._ctx = r["executionContextId"]
        return self._ctx

    def _avaliar(self, expressao: str, por_valor: bool, timeout: float):
        for tentativa in range(3):
            try:
                r = self._con.chamar("Runtime.evaluate", {
                    "expression": expressao, "contextId": self._contexto(novo=tentativa > 0),
                    "returnByValue": por_valor, "awaitPromise": True, "objectGroup": GRUPO}, self.sessao,
                    timeout=timeout)
            except ErroCDP as e:
                if "context" in str(e).lower() and tentativa < 2:   # navegou: contexto antigo morreu
                    time.sleep(0.1)
                    continue
                raise
            if "exceptionDetails" in r:
                d = r["exceptionDetails"]
                txt = (d.get("exception") or {}).get("description") or d.get("text")
                if "context" in str(txt).lower() and tentativa < 2:
                    continue
                raise ErroCDP(f"JS: {txt}")
            return r.get("result", {})
        raise ErroCDP("contexto do frame indisponivel")

    def js(self, expressao: str, *args, timeout: float = 30):
        """Avalia `expressao` no mundo isolado deste frame. Com args, `expressao` e uma funcao: (a, b) => ...
        Devolve o valor (JSON). O DOM e o mesmo da pagina; as variaveis globais nao."""
        if args:
            expressao = f"({expressao})(...{json.dumps(list(args))})"
        return self._avaliar(expressao, True, timeout).get("value")

    def _chamar_em(self, objeto: str, funcao: str, *args, timeout: float = 30):
        r = self._con.chamar("Runtime.callFunctionOn", {
            "objectId": objeto, "functionDeclaration": funcao, "returnByValue": True, "awaitPromise": True,
            "arguments": [{"value": a} for a in args]}, self.sessao, timeout=timeout)
        if "exceptionDetails" in r:
            raise ErroCDP(f"JS: {(r['exceptionDetails'].get('exception') or {}).get('description')}")
        return r.get("result", {}).get("value")

    # ---------------------------------------------------------------- localizar elementos
    def elemento(self, seletor: str, indice: int = 0) -> str | None:
        """objectId (no mundo isolado) do elemento, ou None. Procura no DOM normal e em shadow DOM aberto pelo
        JavaScript; se nao achar, procura tambem em shadow DOM FECHADO pelo dominio DOM."""
        r = self._avaliar(f"({_QFN})({json.dumps(seletor)}, {int(indice)})", False, 30)
        if r.get("objectId") and r.get("subtype") != "null":
            return r["objectId"]
        return self._elemento_fechado(seletor, indice)

    def _elemento_fechado(self, seletor: str, indice: int) -> str | None:
        """Shadow DOM fechado: a arvore do dominio DOM com pierce=True mostra as raizes fechadas; consultamos em
        cada uma e resolvemos o no para o nosso mundo isolado."""
        try:
            raiz = self._con.chamar("DOM.getDocument", {"depth": -1, "pierce": True}, self.sessao)["root"]
        except ErroCDP:
            return None
        doc = self._documento_do_frame(raiz)
        if doc is None:
            return None
        raizes_fechadas: list[int] = []

        def andar(no, dentro_de_outro_frame=False):
            for sr in no.get("shadowRoots", []):
                if sr.get("shadowRootType") == "closed":
                    raizes_fechadas.append(sr["nodeId"])
                andar(sr)
            for f in no.get("children", []):
                andar(f)
            # nao desce no documento de iframes (cada frame se procura no proprio Quadro)
        andar(doc)
        n = 0
        for rid in raizes_fechadas:
            try:
                ids = self._con.chamar("DOM.querySelectorAll", {"nodeId": rid, "selector": seletor},
                                       self.sessao)["nodeIds"]
            except ErroCDP:
                continue
            for nid in ids:
                if n == indice:
                    obj = self._con.chamar("DOM.resolveNode", {"nodeId": nid, "objectGroup": GRUPO,
                                                               "executionContextId": self._contexto()},
                                           self.sessao)["object"]
                    return obj.get("objectId")
                n += 1
        return None

    def _documento_do_frame(self, raiz: dict) -> dict | None:
        if self.pai is None or self.pai.sessao != self.sessao:
            return raiz                                            # frame principal desta sessao

        def busca(no):
            if no.get("frameId") == self.frame_id and no.get("contentDocument"):
                return no["contentDocument"]
            for lista in (no.get("children", []), no.get("shadowRoots", []),
                          [no["contentDocument"]] if no.get("contentDocument") else []):
                for f in lista:
                    r = busca(f)
                    if r:
                        return r
            return None
        return busca(raiz)

    def liberar(self):
        """Solta os objetos que pegamos (o Chrome guarda ate liberar)."""
        try:
            self._con.chamar("Runtime.releaseObjectGroup", {"objectGroup": GRUPO}, self.sessao)
        except ErroCDP:
            pass

    # ---------------------------------------------------------------- posicao do frame na tela
    def deslocamento(self) -> tuple[float, float]:
        """Canto do conteudo deste frame em coordenadas da janela principal (soma dos iframes ate o topo).
        Usa DOM.getFrameOwner + DOM.getBoxModel: funciona ate com o iframe dentro de shadow DOM fechado."""
        if self.pai is None:
            return 0.0, 0.0
        dono = self._con.chamar("DOM.getFrameOwner", {"frameId": self.frame_id}, self.pai.sessao)
        caixa = self._con.chamar("DOM.getBoxModel", {"backendNodeId": dono["backendNodeId"]}, self.pai.sessao)["model"]
        q = caixa["content"]
        px, py = self.pai.deslocamento()
        return px + q[0], py + q[1]

    # ---------------------------------------------------------------- elementos
    def caixa(self, seletor: str, indice: int = 0, rolar: bool = True):
        """Caixa (x, y, w, h em coords da janela) e estado do elemento, ou None."""
        obj = self.elemento(seletor, indice)
        if not obj:
            return None
        r = self._chamar_em(obj, _FN_CAIXA, rolar)
        if not r:
            return None
        dx, dy = self.deslocamento()
        r["x"] += dx
        r["y"] += dy
        r["_obj"] = obj
        return r

    def existe(self, seletor: str) -> bool:
        return self.elemento(seletor) is not None

    def contar(self, seletor: str) -> int:
        return int(self.js(_JS_CONTA, seletor) or 0)

    def esperar(self, seletor: str, timeout: float = 15, visivel: bool = True):
        fim = time.time() + timeout
        while time.time() < fim:
            try:
                c = self.caixa(seletor, rolar=False)
                if c and (c["visivel"] or not visivel):
                    return c
            except ErroCDP:
                pass
            # este sleep e so o NOSSO polling (nunca um evento no navegador) - encurtar so reduz o
            # atraso para perceber que o elemento ja apareceu, sem mudar nada visivel ao site.
            time.sleep(0.08)
        raise Tempo(f"elemento {seletor!r} nao apareceu em {timeout}s ({self.url[:80]})")

    def esperar_js(self, expressao: str, timeout: float = 15, intervalo: float = 0.1):
        fim = time.time() + timeout
        while time.time() < fim:
            try:
                v = self.js(expressao)
                if v:
                    return v
            except ErroCDP:
                pass
            time.sleep(intervalo)
        raise Tempo(f"condicao nao satisfeita em {timeout}s: {expressao[:80]}")

    def clicar(self, seletor: str, indice: int = 0, timeout: float = 15, esperar_livre: float = 3):
        """Espera aparecer, parar de mexer e ficar livre (sem nada por cima), e clica com o mouse."""
        self.liberar()                                          # solta os objetos das acoes anteriores
        self.esperar(seletor, timeout)
        c = _estavel(lambda: self.caixa(seletor, indice))
        if not c["habilitado"]:
            raise ErroCDP(f"elemento {seletor!r} desabilitado")
        fim = time.time() + esperar_livre
        while c.get("coberto") and time.time() < fim:      # aviso de cookie, carregando...: espera sair
            time.sleep(0.08)
            c = self.caixa(seletor, indice) or c
        if c.get("coberto"):
            raise ErroCDP(f"elemento {seletor!r} coberto por {c['coberto']}")
        x, y = humano.ponto_no_alvo(c, self.aba.nav.estilo)
        self.aba.mouse.clicar(x, y, largura_alvo=c["w"])
        return c

    def digitar(self, seletor: str, texto: str, limpar: bool = True, timeout: float = 15, conferir: bool = True,
                modo: str | None = None):
        """Clica no campo e digita tecla por tecla (eventos reais: funciona com mascaras de campo).
        limpar: apaga o que houver com Ctrl+A e Backspace, como uma pessoa. conferir: avisa se o valor final nao
        contem o texto (mascara pode reformatar; por isso so aviso, nao erro).
        modo: 'humana' ou 'rapida' (sem pausas); None usa o escolhido no Navegador(digitacao=...)."""
        modo = _modo_digitacao(modo or self.aba.nav.digitacao)
        pausa = (lambda a, b: None) if modo == "rapida" else (lambda a, b: time.sleep(random.uniform(a, b)))
        c = self.clicar(seletor, timeout=timeout)
        if not self._chamar_em(c["_obj"], _FN_FOCO):
            time.sleep(0.15)
        if limpar and (self._chamar_em(c["_obj"], _FN_VALOR) or ""):
            self.aba.teclado.atalho("Control", "a")
            pausa(0.08, 0.2)
            self.aba.teclado.tecla("Backspace")
            if self._chamar_em(c["_obj"], _FN_VALOR):           # algumas mascaras ignoram Ctrl+A
                self._chamar_em(c["_obj"], "function() { this.select && this.select() }")
                self.aba.teclado.tecla("Backspace")
            pausa(0.1, 0.3)
        self.aba.teclado.digitar(texto, modo=modo)
        if conferir:
            v = self._chamar_em(c["_obj"], _FN_VALOR)
            if v is not None and texto not in v and "".join(ch for ch in texto if ch.isalnum()) not in \
                    "".join(ch for ch in v if ch.isalnum()):
                log.warning("campo %s ficou com %r (digitado %r)", seletor, v, texto)

    def selecionar(self, seletor: str, texto: str | None = None, valor: str | None = None, timeout: float = 15):
        """Escolhe uma opcao de <select> como uma pessoa no teclado: clica, anda com as setas e confirma com Enter.
        Os eventos input/change saem do proprio Chrome (confiaveis)."""
        c = self.clicar(seletor, timeout=timeout)
        info = self._chamar_em(c["_obj"], _FN_OPCOES)
        alvo = next((i for i, o in enumerate(info["opcoes"])
                     if (valor is not None and o["valor"] == valor) or (texto is not None and o["texto"] == texto)),
                    None)
        if alvo is None:
            self.aba.teclado.tecla("Escape")
            raise ErroCDP(f"opcao {texto or valor!r} nao existe em {seletor!r}")
        atual = max(info["atual"], 0)
        # MEDIDO com 5 navegadores em paralelo: 2 de 100 selecoes pararam antes (setas perdidas
        # enquanto a lista abria). Uma pessoa olha, reabre e corrige; aqui ate 2 correcoes.
        for tentativa in range(3):
            if tentativa:
                time.sleep(random.uniform(0.3, 0.6))
                self.clicar(seletor, timeout=timeout)
            time.sleep(random.uniform(0.25, 0.5) * (1 + tentativa))   # a lista abre
            passo = "ArrowDown" if alvo > atual else "ArrowUp"
            for _ in range(abs(alvo - atual)):
                self.aba.teclado.tecla(passo)
                time.sleep(random.uniform(0.06, 0.16))
            time.sleep(random.uniform(0.15, 0.35))
            self.aba.teclado.tecla("Enter")
            time.sleep(0.15)
            final = self._chamar_em(c["_obj"], "function() { return this.selectedIndex }")
            if final == alvo:
                return
            log.info("selecao em %r parou no indice %s (alvo %s); corrigindo", seletor, final, alvo)
            atual = max(final if isinstance(final, int) else 0, 0)
        raise ErroCDP(f"selecao em {seletor!r} ficou no indice {final}, esperado {alvo}")

    def enviar_arquivo(self, seletor: str, caminhos: list[str] | str):
        """Coloca arquivo(s) num <input type=file> sem abrir a janela do Windows."""
        if isinstance(caminhos, str):
            caminhos = [caminhos]
        obj = self.elemento(seletor)
        if not obj:
            raise ErroCDP(f"campo de arquivo {seletor!r} nao encontrado")
        no = self._con.chamar("DOM.describeNode", {"objectId": obj}, self.sessao)["node"]
        self._con.chamar("DOM.setFileInputFiles", {"files": [os.path.abspath(c) for c in caminhos],
                                                   "backendNodeId": no["backendNodeId"]}, self.sessao)

    def texto(self, seletor: str) -> str | None:
        obj = self.elemento(seletor)
        return self._chamar_em(obj, _FN_TEXTO) if obj else None

    def valor(self, seletor: str) -> str | None:
        obj = self.elemento(seletor)
        return self._chamar_em(obj, _FN_VALOR) if obj else None

    def atributo(self, seletor: str, nome: str) -> str | None:
        obj = self.elemento(seletor)
        return self._chamar_em(obj, _FN_ATRIB, nome) if obj else None

    def html(self) -> str:
        return self.js("document.documentElement.outerHTML")

    def baixar(self, url: str) -> bytes:
        """Baixa pelo proprio frame (mesma origem, cookies e TLS do navegador)."""
        b64 = self.js("""async (u) => { const r = await fetch(u, {credentials: 'include'});
            if (!r.ok) return 'ERRO:' + r.status; const b = new Uint8Array(await r.arrayBuffer());
            let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
            return btoa(s); }""", url, timeout=60)
        if isinstance(b64, str) and b64.startswith("ERRO:"):
            raise ErroCDP(f"download {url[:80]}: HTTP {b64[5:]}")
        return base64.b64decode(b64)


# ============================================================================ saidas de entrada
class SaidaCDP:
    """Eventos pelo Input.* do CDP: confiaveis (isTrusted) e independentes do foco do Windows."""

    def __init__(self, aba: "Aba"):
        self.aba = aba

    def _m(self, p):
        self.aba.nav.con.chamar("Input.dispatchMouseEvent", p, self.aba.sessao)

    # Medido (laboratorio/comparar_entrada.py): mouse real da pressure=0.5 com botao apertado e 0 solto;
    # o CDP da 0 sempre, a menos que passemos force.
    def mover(self, x, y, botoes=0, mods=0):
        self._m({"type": "mouseMoved", "x": x, "y": y, "buttons": botoes, "modifiers": mods,
                 "button": "left" if botoes & 1 else "none", "pointerType": "mouse", "force": 0.5 if botoes else 0})

    def apertar(self, x, y, botao="left", vezes=1, mods=0):
        self._m({"type": "mousePressed", "x": x, "y": y, "button": botao, "buttons": 1 if botao == "left" else 2,
                 "clickCount": vezes, "modifiers": mods, "pointerType": "mouse", "force": 0.5})

    def soltar(self, x, y, botao="left", vezes=1, mods=0):
        self._m({"type": "mouseReleased", "x": x, "y": y, "button": botao, "buttons": 0, "clickCount": vezes,
                 "modifiers": mods, "pointerType": "mouse"})

    def roda(self, x, y, dentes):
        self._m({"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": 100 * dentes, "pointerType": "mouse"})

    def tecla(self, g: Golpe | None, desce: bool, mods: int):
        """g=None e o Shift esquerdo."""
        if g is None:
            p = {"type": "rawKeyDown" if desce else "keyUp", "key": "Shift", "code": "ShiftLeft",
                 "windowsVirtualKeyCode": 16, "nativeVirtualKeyCode": 16, "location": 1, "modifiers": mods}
        else:
            key = g.key if desce else g.key_up
            if not desce and len(key) == 1 and key.isalpha():
                key = key.upper() if mods & 8 else key.lower()   # keyup reflete o Shift do momento
            p = {"type": ("keyDown" if g.texto else "rawKeyDown") if desce else "keyUp", "key": key, "code": g.code,
                 "windowsVirtualKeyCode": g.vk, "nativeVirtualKeyCode": g.vk, "modifiers": mods}
            if desce and g.texto:
                p["text"] = g.texto
                p["unmodifiedText"] = g.texto.lower() if g.texto.isalpha() else g.texto
            if g.key in ("Control", "Alt"):
                p["location"] = 1
        self.aba.nav.con.chamar("Input.dispatchKeyEvent", p, self.aba.sessao)

    def inserir(self, texto: str):
        self.aba.nav.con.chamar("Input.insertText", {"text": texto}, self.aba.sessao)

    def pronto(self):
        pass


class SaidaSistema:
    """Eventos reais do Windows (SendInput). Converte coordenadas da pagina em pixel fisico da tela."""

    def __init__(self, aba: "Aba"):
        from . import sistema
        self.s = sistema
        self.aba = aba
        self._origem = None       # canto do conteudo da pagina em DIP (= screenX - clientX de um evento real)
        self._janela = None

    # ---------------------------------------------------------------- calibracao
    def _medidas(self):
        return self.aba.principal.js("[screenX, screenY, outerWidth, outerHeight, innerWidth, innerHeight, "
                                     "devicePixelRatio]")

    def _calibrar(self):
        sx, sy, ow, oh, iw, ih, dpr = self._medidas()
        esc = self.s.escala_sistema()
        borda = (ow - iw) / 2
        est = (sx + borda, sy + (oh - ih) - borda)
        # ouvinte no mundo isolado (a pagina nao ve): o primeiro mousemove real da a origem exata do conteudo
        self.aba.principal.js("""(() => { if (!window.__calOn) { window.__calOn = 1;
            addEventListener('mousemove', e => { if (e.isTrusted) window.__cal =
              {dx: e.screenX - e.clientX, dy: e.screenY - e.clientY}; }, true); } window.__cal = {}; })()""")
        cx, cy = iw * random.uniform(0.4, 0.6), ih * random.uniform(0.4, 0.6)
        zoom = dpr / esc
        alvo = ((est[0] + cx * zoom) * esc, (est[1] + cy * zoom) * esc)
        ox, oy = self.s.cursor()
        for (x, y, dt) in humano.trajetoria(ox, oy, *alvo, largura_alvo=200, e=self.aba.nav.estilo):
            self.s.mover_para(x, y)
            time.sleep(dt / 1000)
        time.sleep(0.12)
        cal = self.aba.principal.js("window.__cal") or {}
        self._origem = (cal["dx"], cal["dy"]) if "dx" in cal else est
        self._zoom, self._esc = zoom, esc
        self._janela = (sx, sy, ow, oh)
        self.aba.mouse.x, self.aba.mouse.y = cx, cy
        if "dx" not in cal:
            log.warning("calibracao do cursor sem evento real; usando estimativa %s", est)

    def _fisico(self, x, y):
        return (self._origem[0] + x * self._zoom) * self._esc, (self._origem[1] + y * self._zoom) * self._esc

    def pronto(self):
        """Antes de cada acao: Chrome na frente (senao a tecla iria para outro programa) e calibracao valida."""
        pid = self.aba.nav.proc.pid
        if not self.s.janela_frente(pid):
            self.aba.trazer_para_frente()
            if not self.s.janela_frente(pid):
                raise ErroCDP("a janela do Chrome nao esta na frente; parei para nao digitar em outro programa")
        if self._origem is None or tuple(self._medidas()[:4]) != self._janela:
            self._calibrar()

    # ---------------------------------------------------------------- acoes
    def mover(self, x, y, botoes=0, mods=0):
        self.s.mover_para(*self._fisico(x, y))

    def apertar(self, x, y, botao="left", vezes=1, mods=0):
        self.s.mover_para(*self._fisico(x, y))
        self.s.botao(True, direito=botao == "right")

    def soltar(self, x, y, botao="left", vezes=1, mods=0):
        self.s.botao(False, direito=botao == "right")

    def roda(self, x, y, dentes):
        self.s.roda(dentes)

    def tecla(self, g: Golpe | None, desce: bool, mods: int):
        if g is None:
            self.s.tecla(0xA0, desce)                              # VK_LSHIFT
        elif g.key == "Control":
            self.s.tecla(0xA2, desce)                              # VK_LCONTROL
        elif g.key == "Alt":
            self.s.tecla(0xA4, desce)
        else:
            self.s.tecla(g.vk, desce)

    def inserir(self, texto: str):
        SaidaCDP(self.aba).inserir(texto)


# ============================================================================ mouse e teclado (comportamento)
class Mouse:
    def __init__(self, aba: "Aba"):
        self.aba = aba
        self.x = random.uniform(200, 600)
        self.y = random.uniform(150, 400)
        self.ultimo_mov = 0.0          # time.time() do ultimo movimento
        self.pegar_mouse = True        # desligavel para medir o efeito

    @property
    def _s(self):
        return self.aba.saida

    @property
    def _e(self) -> humano.Estilo:
        return self.aba.nav.estilo

    def _pegar_mouse(self):
        """Mao voltando do teclado para o mouse: um deslocamento curto e uma pausa antes de mirar.
        Medido (fingerprint-scan, 4 rodadas): NAO mudou a nota; fica por ser o gesto humano normal."""
        ang = random.uniform(0, 2 * math.pi)
        d = random.uniform(6, 30)
        alvo = (self.x + math.cos(ang) * d, self.y + math.sin(ang) * d)
        self._percorrer(humano.trajetoria(self.x, self.y, *alvo, largura_alvo=60, sem_pressa=True, e=self._e))
        self.x, self.y = alvo
        time.sleep(random.lognormvariate(-1.6, 0.45))          # ~200 ms olhando para onde ir

    def mover(self, x, y, largura_alvo: float = 40, botoes: int = 0, sem_pressa: bool = False):
        """Leva o ponteiro ate (x, y) com trajetoria humana (humano.trajetoria)."""
        self._s.pronto()
        if self.pegar_mouse and time.time() - self.ultimo_mov > 1.0 and self.ultimo_mov:
            self._pegar_mouse()
        self._percorrer(humano.trajetoria(self.x, self.y, x, y, largura_alvo, sem_pressa, self._e), botoes)
        self.x, self.y = x, y

    def _percorrer(self, pontos, botoes=0):
        """Emite os pontos no relogio do plano (desconta o tempo de cada chamada, senao a cadencia fica lenta)."""
        t0 = time.perf_counter()
        alvo = 0.0
        for (px, py, dt) in pontos:
            alvo += dt / 1000
            self._s.mover(round(px, 2), round(py, 2), botoes)
            self.x, self.y = px, py
            falta = alvo - (time.perf_counter() - t0)
            if falta > 0:
                time.sleep(falta)
        self.ultimo_mov = time.time()

    def clicar(self, x, y, largura_alvo: float = 40, botao: str = "left", duplo: bool = False):
        self.mover(x, y, largura_alvo)
        time.sleep(humano.espera_antes_clique(self._e))
        for vez in (1, 2) if duplo else (1,):
            self._s.apertar(x, y, botao, vez)
            time.sleep(humano.tempo_botao_apertado(self._e))
            self._s.soltar(x, y, botao, vez)
            if duplo and vez == 1:
                time.sleep(random.uniform(0.07, 0.14))

    def rolar(self, dy: float, x: float | None = None, y: float | None = None):
        """Roda do mouse em 'dentes' (100 px no Chrome), com ritmo de dedo: rajadas e pausas."""
        self._s.pronto()
        if x is not None and y is not None:
            self.mover(x, y)
        dentes = max(1, round(abs(dy) / 100))
        sinal = 1 if dy > 0 else -1
        for i in range(dentes):
            self._s.roda(self.x, self.y, sinal)
            time.sleep(random.lognormvariate(-3.0, 0.4) if i % random.randint(3, 5) else random.uniform(0.12, 0.3))

    def arrastar(self, x0, y0, x1, y1):
        self.mover(x0, y0)
        time.sleep(humano.espera_antes_clique(self._e))
        self._s.apertar(x0, y0)
        time.sleep(random.uniform(0.08, 0.18))
        self._s.pronto()
        self._percorrer(humano.trajetoria(x0, y0, x1, y1, 30, e=self._e), botoes=1)
        self.x, self.y = x1, y1
        time.sleep(random.uniform(0.05, 0.12))
        self._s.soltar(x1, y1)

    def passear(self, n: int = 3, area: tuple[float, float, float, float] | None = None):
        """Movimentos a toa (ler a pagina, procurar o campo): da 'historia' ao ponteiro antes da primeira acao."""
        if area is None:
            w, h = self.aba.principal.js("[innerWidth, innerHeight]")
            area = (w * 0.1, h * 0.1, w * 0.9, h * 0.85)
        for _ in range(n):
            self.mover(random.uniform(area[0], area[2]), random.uniform(area[1], area[3]), largura_alvo=120,
                       sem_pressa=True)
            time.sleep(random.lognormvariate(-1.2, 0.6))


class Teclado:
    def __init__(self, aba: "Aba"):
        self.aba = aba
        self.layout = aba.nav.layout

    @property
    def _s(self):
        return self.aba.saida

    def tecla(self, nome: str, mods: int = 0):
        """Uma tecla de controle (Enter, Tab, Backspace, Escape, setas, Delete, Home, End...)."""
        self._s.pronto()
        g = self.layout.especial(nome)
        self._s.tecla(g, True, mods)
        time.sleep(humano.tempo_tecla_apertada(self.aba.nav.estilo))   # ~80 ms apertada
        self._s.tecla(g, False, mods)

    def atalho(self, modificador: str, letra: str):
        """Ctrl+A, Ctrl+C... (modificador 'Control' ou 'Alt')."""
        self._s.pronto()
        m = self.layout.especial(modificador)
        bit = {"Alt": 1, "Control": 2}[modificador]
        g = self.layout.golpes(letra.lower())[0]
        g = Golpe(g.code, g.vk, g.key, "", False)              # com Ctrl nao insere texto
        self._s.tecla(m, True, bit)
        time.sleep(random.uniform(0.06, 0.14))
        self._s.tecla(g, True, bit)
        time.sleep(random.uniform(0.06, 0.12))
        self._s.tecla(g, False, bit)
        time.sleep(random.uniform(0.04, 0.10))
        self._s.tecla(m, False, 0)

    def digitar(self, texto: str, ritmo: float = 1.0, modo: str | None = None):
        """Digita o texto. modo='humana' (padrao do Navegador): ritmo de uma pessoa (humano.plano_digitacao).
        modo='rapida': as mesmas teclas sem pausa nenhuma (humano.plano_rapido). None usa o do Navegador.
        Caractere que o layout nao produz (emoji, simbolo raro) entra por insercao direta, e isso fica no log."""
        modo = _modo_digitacao(modo or self.aba.nav.digitacao)
        rapida = modo == "rapida"
        self._s.pronto()
        blocos: list[list[Golpe] | str] = []
        for ch in texto:
            g = self.layout.golpes(ch)
            if g and not any(x.altgr for x in g):
                blocos.append(g)
            else:
                blocos.append(ch)
        i = 0
        while i < len(blocos):
            j = i
            while j < len(blocos) and not isinstance(blocos[j], str):
                j += 1
            if j > i:
                self._executar(humano.plano_rapido(blocos[i:j]) if rapida
                               else humano.plano_digitacao(blocos[i:j], ritmo, self.aba.nav.estilo))
            if j < len(blocos):
                log.info("caractere %r sem tecla no layout: insercao direta", blocos[j])
                self._s.inserir(blocos[j])
                if not rapida:
                    time.sleep(random.uniform(0.1, 0.25))
                j += 1
            i = j

    def _executar(self, acoes: list[humano.Acao]):
        t0 = time.perf_counter()
        for a in acoes:
            falta = a.t - (time.perf_counter() - t0)
            if falta > 0:
                time.sleep(falta)
            self._s.tecla(a.golpe, a.tipo == "desce", 8 if a.shift else 0)


# ============================================================================ aba
class Aba:
    def __init__(self, nav: "Navegador", target_id: str):
        self.nav = nav
        self.target_id = target_id
        self.sessao = nav.con.chamar("Target.attachToTarget", {"targetId": target_id, "flatten": True})["sessionId"]
        self.filhos: dict[str, dict] = {}       # targetId do iframe de outro processo -> {sessao, url}
        self.dialogos: list[dict] = []
        self.saida = SaidaSistema(self) if nav.entrada == "sistema" else SaidaCDP(self)
        self.mouse = Mouse(self)
        self.teclado = Teclado(self)
        nav._abas_por_sessao[self.sessao] = self
        if nav.page_enable:
            nav.con.chamar("Page.enable", {}, self.sessao)  # eventos de carga e de dialogo (alert/confirm)
        if nav.foco_emulado:
            # a pagina se ve com foco mesmo com outra janela na frente: teclado chegando numa pagina sem foco
            # (document.hasFocus() false) nao acontece com gente
            nav.con.chamar("Emulation.setFocusEmulationEnabled", {"enabled": True}, self.sessao)
        nav._aplicar_fuso(self.sessao)
        self._auto_attach(self.sessao)

    def _auto_attach(self, sessao):
        self.nav.con.chamar("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": False,
                                                     "flatten": True}, sessao)

    # ---------------------------------------------------------------- frames
    @property
    def principal(self) -> Quadro:
        return self.quadros()[0]

    def quadros(self) -> list[Quadro]:
        """Todos os frames: os do processo da pagina e os iframes de outra origem (cada um na sua sessao)."""
        out: list[Quadro] = []
        oopif = dict(self.filhos)

        def andar(no, sessao, pai):
            fr = no["frame"]
            if fr["id"] in oopif and sessao != oopif[fr["id"]]["sessao"]:
                s = oopif[fr["id"]]["sessao"]                  # este frame pertence a outra sessao: desce por ela
                try:
                    arv = self.nav.con.chamar("Page.getFrameTree", {}, s)["frameTree"]
                except ErroCDP:
                    return
                andar(arv, s, pai)
                return
            q = self.nav._quadro_cache(self, sessao, fr["id"], fr.get("url", "") + fr.get("urlFragment", ""),
                                       fr.get("name", ""), pai)
            out.append(q)
            for filho in no.get("childFrames", []):
                andar(filho, sessao, q)

        arv = self.nav.con.chamar("Page.getFrameTree", {}, self.sessao)["frameTree"]
        andar(arv, self.sessao, None)
        # Medido (Chrome 157, reCAPTCHA do google.com dentro de um site de terceiro): o Page.getFrameTree da pagina
        # NAO lista os iframes de outro processo; so o auto-attach os ve. Sem isto, aba.quadro('bframe') nunca
        # achava o desafio do reCAPTCHA em site de terceiro (na demo do proprio google.com, mesmo processo, achava).
        # Pendura cada um no frame pai (parentFrameId) ou, sem ele, na raiz da sessao que o anexou.
        vistos = {q.frame_id for q in out}
        faltando = [(tid, f) for tid, f in oopif.items() if tid not in vistos]
        for _ in range(4):                                  # iframe dentro de iframe: o pai pode entrar so na volta
            resto = []
            for tid, f in faltando:
                if any(q.frame_id == tid for q in out):
                    continue
                pai = next((q for q in out if f.get("frame_pai") and q.frame_id == f["frame_pai"]), None) or \
                    next((q for q in out if q.sessao == f.get("sessao_pai") and
                          (q.pai is None or q.pai.sessao != q.sessao)), None)
                if pai is None:
                    resto.append((tid, f))
                    continue
                try:
                    sub = self.nav.con.chamar("Page.getFrameTree", {}, f["sessao"])["frameTree"]
                except ErroCDP:
                    continue
                andar(sub, f["sessao"], pai)
            if not resto or len(resto) == len(faltando):
                break
            faltando = resto
        return out

    def quadro(self, url_contem: str = "", nome: str = "", visivel: bool | None = None,
               timeout: float = 15) -> Quadro:
        """Primeiro frame cuja URL contem `url_contem` (e, se pedido, cujo iframe esta visivel na tela)."""
        fim = time.time() + timeout
        while True:
            for q in self.quadros():
                if url_contem and url_contem not in q.url:
                    continue
                if nome and q.nome != nome:
                    continue
                if visivel is not None and q.pai is not None:
                    try:
                        if self.iframe_visivel(q) != visivel:
                            continue
                    except ErroCDP:
                        continue
                return q
            if time.time() > fim:
                raise Tempo(f"frame com {url_contem or nome!r} nao apareceu")
            time.sleep(0.08)

    def iframe_visivel(self, q: Quadro) -> bool:
        con = self.nav.con
        dono = con.chamar("DOM.getFrameOwner", {"frameId": q.frame_id}, q.pai.sessao)
        obj = con.chamar("DOM.resolveNode", {"backendNodeId": dono["backendNodeId"], "objectGroup": GRUPO,
                                            "executionContextId": q.pai._contexto()}, q.pai.sessao)["object"]
        return bool(q.pai._chamar_em(obj["objectId"], "function(){const r=this.getBoundingClientRect(),"
                                     "s=getComputedStyle(this);return s.visibility!=='hidden'&&+s.opacity>0&&"
                                     "r.width>0&&r.height>0&&r.top>=0&&r.top<innerHeight}"))

    # ---------------------------------------------------------------- atalhos para o frame principal
    def js(self, *a, **k):
        return self.principal.js(*a, **k)

    def clicar(self, *a, **k):
        return self.principal.clicar(*a, **k)

    def digitar(self, *a, **k):
        return self.principal.digitar(*a, **k)

    def selecionar(self, *a, **k):
        return self.principal.selecionar(*a, **k)

    def enviar_arquivo(self, *a, **k):
        return self.principal.enviar_arquivo(*a, **k)

    def esperar(self, *a, **k):
        return self.principal.esperar(*a, **k)

    def esperar_js(self, *a, **k):
        return self.principal.esperar_js(*a, **k)

    def texto(self, *a, **k):
        return self.principal.texto(*a, **k)

    def valor(self, *a, **k):
        return self.principal.valor(*a, **k)

    def existe(self, *a, **k):
        return self.principal.existe(*a, **k)

    def js_pagina(self, expressao: str):
        """Avalia no MUNDO DA PAGINA (le globais como window.__NEXT_DATA__). Quebra a regra do mundo isolado:
        um getter armadilhado pode notar a leitura. Use so para ler resultado DEPOIS da parte sensivel."""
        r = self.nav.con.chamar("Runtime.evaluate", {"expression": expressao, "returnByValue": True,
                                                     "awaitPromise": True}, self.sessao)
        if "exceptionDetails" in r:
            raise ErroCDP(f"JS (pagina): {r['exceptionDetails'].get('text')}")
        return r.get("result", {}).get("value")

    # ---------------------------------------------------------------- navegacao
    def ir(self, url: str, timeout: float = 60, esperar: str = "complete"):
        q = self.principal
        try:
            q.js("window.__m = 1")              # marca no mundo isolado: some quando o documento troca
        except ErroCDP:
            pass
        r = self.nav.con.chamar("Page.navigate", {"url": url}, self.sessao, timeout=timeout)
        if r.get("errorText"):
            raise ErroCDP(f"navegacao falhou: {r['errorText']}")
        if not r.get("loaderId"):               # mesma pagina (so mudou o #): o documento nao troca
            time.sleep(0.2)
            return
        self.esperar_carga(timeout, esperar)

    def esperar_carga(self, timeout: float = 60, estado: str = "complete"):
        fim = time.time() + timeout
        aceitos = ("complete",) if estado == "complete" else ("interactive", "complete")
        while time.time() < fim:
            try:
                q = self.principal
                q._ctx = None
                st = q.js("[document.readyState, typeof window.__m]")
                if st and st[0] in aceitos and st[1] == "undefined":
                    return
            except (ErroCDP, Tempo):
                pass
            time.sleep(0.08)      # so o nosso polling; nao e visivel ao site (ver nota em Quadro.esperar)
        raise Tempo(f"pagina nao carregou em {timeout}s")

    def esperar_responder(self, timeout: float = 120, folga: float = 2.0):
        """Espera a pagina destravar. Alguns sites (ex.: BrowserScan) bloqueiam o processo da pagina por ~1 min
        com calculos; nesse tempo nenhum comando do CDP responde, nem o mouse."""
        fim = time.time() + timeout
        seguidas = 0
        ctx = None
        while time.time() < fim:
            t = time.time()
            try:
                if ctx is None:          # cria o mundo isolado do frame principal sem passar por Page.getFrameTree
                    arv = self.nav.con.chamar("Page.getFrameTree", {}, self.sessao, timeout=3)["frameTree"]
                    ctx = self.nav.con.chamar("Page.createIsolatedWorld", {"frameId": arv["frame"]["id"],
                                                                          "worldName": self.nav.mundo},
                                              self.sessao, timeout=3)["executionContextId"]
                self.nav.con.chamar("Runtime.evaluate", {"expression": "1", "contextId": ctx, "returnByValue": True},
                                    self.sessao, timeout=3)
                seguidas = seguidas + 1 if time.time() - t < 0.5 else 0
                if seguidas * 0.5 >= folga:
                    return
            except Tempo:
                seguidas = 0
            except ErroCDP:
                seguidas, ctx = 0, None
            time.sleep(0.5)
        raise Tempo(f"pagina continuou travada por {timeout}s")

    @property
    def url(self) -> str:
        return self.principal.url

    def trazer_para_frente(self):
        self.nav.con.chamar("Page.bringToFront", {}, self.sessao)
        if self.nav.entrada == "sistema":
            from . import sistema
            sistema.focar_janela(self.nav.proc.pid)

    def captura(self, caminho: str | None = None) -> bytes:
        png = base64.b64decode(self.nav.con.chamar("Page.captureScreenshot", {"format": "png"}, self.sessao)["data"])
        if caminho:
            with open(caminho, "wb") as f:
                f.write(png)
        return png

    def responder_dialogo(self, aceitar: bool = True, texto: str = ""):
        self.nav.con.chamar("Page.handleJavaScriptDialog", {"accept": aceitar, "promptText": texto}, self.sessao)

    def fechar(self):
        try:
            self.nav.con.chamar("Target.closeTarget", {"targetId": self.target_id})
        except ErroCDP:
            pass


# ============================================================================ navegador
class Navegador:
    """Abre o Chrome instalado com porta de depuracao e controla por CDP.

    perfil: pasta de perfil persistente (None = temporaria, apagada no fechar).
    janela: tamanho da janela real (nao e emulacao).
    proxy: 'http://host:porta', 'socks5://host:porta', 'http://usuario:senha@host:porta' ou
        'host:porta:usuario:senha'. Com senha, sobe um repassador local (ver proxy_local.py).
    entrada: 'cdp' (padrao; paralelo) ou 'sistema' (mouse/teclado reais do Windows; 1 sessao por vez).
    page_enable: liga o dominio Page (eventos de carga/dialogo). Medido sem efeito no detector (ver testes).
    digitacao: 'humana' (padrao; ritmo de pessoa, ~0,2 s por caractere) ou 'rapida' (mesmas teclas sem pausa;
        mais rapido, mas antibot que mede ritmo de digitacao pode notar). Da para trocar em cada
        digitar(..., modo=...) ou mudando nav.digitacao.
    navegador: 'auto' (padrao: Chrome; se nao houver, Edge), 'chrome' ou 'edge'. exe= tem prioridade.
    fuso: fuso horario IANA do navegador inteiro (ex.: 'America/Sao_Paulo'); None = o do Windows. Ver _ambiente_fuso.
    estilo: humano.Estilo (jeito de mexer o mouse e digitar); None = humano.PADRAO (uma pessoa qualquer).
    saida: so o navegador sai por outra interface: 'modem' (modem 4G USB), 'via:<gateway>' ou um IP local.
        Nao combina com proxy=. Ver proxy_local.SaidaLocal.
    identidade: Identidade (identidade.py) que preenche perfil, proxy, idioma, fuso, janela, navegador e estilo.
        Um argumento passado explicitamente aqui vale mais que o da identidade.
    """

    def __init__(self, perfil: str | None = None, headless: bool = False, janela=None, proxy: str | None = None,
                 exe: str | None = None, args: list[str] | None = None, page_enable: bool = True,
                 idioma: str | None = None, entrada: str = "cdp", posicao: tuple[int, int] | None = None,
                 foco_emulado: bool | None = None, digitacao: str = "humana", navegador: str | None = None,
                 fuso: str | None = None, estilo: humano.Estilo | None = None, identidade=None,
                 saida: str | None = None):
        if identidade is not None:
            perfil = perfil or identidade.pasta_perfil
            proxy = proxy or identidade.proxy_resolvido()
            idioma = idioma or identidade.idioma
            fuso = fuso or identidade.fuso
            janela = janela or identidade.janela
            posicao = posicao or identidade.posicao
            navegador = navegador or identidade.navegador
            estilo = estilo or identidade.estilo
        self.identidade = identidade
        self.estilo = estilo or humano.PADRAO
        self.fuso = fuso
        janela = tuple(janela or (1280, 900))
        self.digitacao = _modo_digitacao(digitacao)
        if entrada not in ("cdp", "sistema"):
            raise ValueError("entrada deve ser 'cdp' ou 'sistema'")
        if entrada == "sistema" and headless:
            raise ValueError("entrada='sistema' precisa de janela visivel")
        self.exe = exe or achar_executavel(navegador or "auto")
        if not self.exe:
            raise FileNotFoundError(f"navegador {navegador or 'Chrome/Edge'} nao encontrado; passe exe=")
        self.eh_edge = "msedge" in os.path.basename(self.exe).lower() or "microsoft-edge" in self.exe.lower()
        self.entrada = entrada
        # no modo sistema o foco e real (a janela precisa estar na frente); no CDP, emulado por padrao
        self.foco_emulado = (entrada == "cdp") if foco_emulado is None else foco_emulado
        self.layout = Layout()
        self._temp = perfil is None
        self.perfil = perfil or tempfile.mkdtemp(prefix="hazebrowser_")
        os.makedirs(self.perfil, exist_ok=True)
        # Medido (Chrome 157): com --remote-debugging-port=0 o Chrome liga navigator.webdriver=true;
        # com uma porta fixa, nao. Por isso sorteamos uma porta livre e passamos o numero.
        porta = _porta_livre()
        cmd = [self.exe, f"--user-data-dir={self.perfil}", f"--remote-debugging-port={porta}", "--no-first-run",
               "--no-default-browser-check", f"--window-size={janela[0]},{janela[1]}"]
        if posicao:
            cmd.append(f"--window-position={posicao[0]},{posicao[1]}")
        # Medido (Chrome 157): janela coberta por outra vira visibilityState=hidden e cada Input.* do CDP leva
        # 5 s para responder (o renderer para de desenhar). Com estas flags fica 'visible' e responde na hora;
        # essencial para varias sessoes em paralelo e para nao 'digitar numa pagina oculta' (sinal de robo).
        cmd += ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                "--disable-background-timer-throttling"]
        if headless:
            cmd.append("--headless=new")
        self._repassador = None
        if saida and proxy:
            raise ValueError("use proxy= ou saida=, nao os dois")
        if saida:
            # so o navegador sai pela interface pedida (ex.: modem 4G); o resto da maquina nao muda de rota
            self.ip_saida = proxy_local.resolver_saida(saida)
            self._repassador = proxy_local.SaidaLocal(self.ip_saida)
            cmd.append(f"--proxy-server={self._repassador.endereco}")
            cmd.append("--force-webrtc-ip-handling-policy=disable_non_proxied_udp")
        if proxy:
            host, pporta, usuario, senha = proxy_local.separar(proxy)
            if usuario:
                # Chrome nao aceita usuario:senha na flag; repassador local injeta a senha (ver proxy_local.py)
                self._repassador = proxy_local.Repassador(host, pporta, usuario, senha or "")
                proxy = self._repassador.endereco
            elif "://" not in proxy:
                proxy = f"http://{host}:{pporta}"
            cmd.append(f"--proxy-server={proxy}")
            # sem isto o WebRTC (STUN por UDP) mostra o IP real ao lado do IP do proxy: IP divergente e sinal
            # classico de proxy em antibot
            cmd.append("--force-webrtc-ip-handling-policy=disable_non_proxied_udp")
        elif os.environ.get("HAZE_SEM_PROXY"):
            # uma rede pode anunciar proxy por WPAD (um proxy corporativo que pede login de dominio); em VM/Sandbox sem
            # dominio o Chrome falha com ERR_INVALID_AUTH_CREDENTIALS. Esta variavel faz sair direto.
            cmd.append("--no-proxy-server")
        if idioma:                                           # idioma do navegador inteiro (pagina e worker iguais)
            cmd.append(f"--lang={idioma}")
        if self.eh_edge:
            # Medido (Edge 158, Windows com conta corporativa): sem isto, 3 de 3 perfis novos ENTRARAM SOZINHOS na
            # conta do Windows (account_info com 1 conta, sync consentido) e abriram edge://sync-confirmation-dialog.
            # O perfil automatizado ficaria ligado a conta de trabalho. Com estas flags: 0 contas, sem dialogo (3 de 3).
            cmd += ["--disable-sync", "--disable-features=msImplicitSignin,msEdgeSyncConsent"]
        # flags extras por maquina, sem mexer no codigo (ex.: no Sandbox a vGPU trava o Chrome; ver testes/sandbox)
        cmd += os.environ.get("HAZE_ARGS_EXTRA", "").split()
        cmd += list(args or []) + ["about:blank"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        fim = time.time() + 30
        ws_url = None
        while ws_url is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/json/version", timeout=2) as r:
                    ws_url = json.loads(r.read())["webSocketDebuggerUrl"]
            except Exception:                                 # noqa: BLE001
                if time.time() > fim or self.proc.poll() is not None:
                    raise Tempo("Chrome nao abriu a porta de depuracao")
                time.sleep(0.15)
        self.porta = porta
        self.con = Conexao(ws_url)
        self.mundo = "w" + "".join(random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=10))
        self.page_enable = page_enable
        self._abas_por_sessao: dict[str, Aba] = {}
        self._quadros: dict[tuple, Quadro] = {}
        self.con.ouvir("Target.attachedToTarget", self._ao_anexar)
        self.con.ouvir("Target.detachedFromTarget", self._ao_soltar)
        self.con.ouvir("Page.javascriptDialogOpening", self._ao_dialogo)
        self.con.ouvir("Target.targetInfoChanged", self._ao_mudar)
        self.con.chamar("Target.setDiscoverTargets", {"discover": True})
        alvo = next(t for t in self.con.chamar("Target.getTargets")["targetInfos"] if t["type"] == "page")
        self.aba = Aba(self, alvo["targetId"])

    # ---------------------------------------------------------------- eventos
    def _ao_anexar(self, p, sessao_pai):
        info, s = p["targetInfo"], p["sessionId"]
        aba = self._aba_de(sessao_pai)
        if info["type"] == "iframe" and aba:
            aba.filhos[info["targetId"]] = {"sessao": s, "url": info.get("url", ""), "sessao_pai": sessao_pai,
                                            "frame_pai": info.get("parentFrameId")}
            self._abas_por_sessao[s] = aba
            try:
                self._aplicar_fuso(s)                        # iframe de outro processo tem o proprio relogio
                aba._auto_attach(s)                          # iframes dentro do iframe
            except Exception:                                # noqa: BLE001
                pass
        elif info["type"] in ("service_worker", "shared_worker", "worker"):
            pass                                             # nao mexe em workers

    def _aba_de(self, sessao):
        return self._abas_por_sessao.get(sessao)

    def _aplicar_fuso(self, sessao):
        """Fuso por Emulation.setTimezoneOverride, em cada sessao de pagina e de iframe de outro processo.
        Medido (Chrome/Edge 158, Windows): a variavel TZ no processo e ignorada (o ICU le o fuso do Windows);
        so a emulacao muda o fuso. Ela troca o fuso padrao do ICU no processo do renderer, entao pagina e worker
        dedicado veem o mesmo. So e chamada com fuso= pedido; sem fuso, nada e emulado."""
        if self.fuso:
            self.con.chamar("Emulation.setTimezoneOverride", {"timezoneId": self.fuso}, sessao)

    def _ao_soltar(self, p, _):
        for aba in set(self._abas_por_sessao.values()):
            for tid, f in list(aba.filhos.items()):
                if f["sessao"] == p.get("sessionId"):
                    aba.filhos.pop(tid, None)
        self._quadros = {k: v for k, v in self._quadros.items() if k[0] != p.get("sessionId")}

    def _ao_mudar(self, p, _):
        info = p["targetInfo"]
        for aba in set(self._abas_por_sessao.values()):
            if info["targetId"] in aba.filhos:
                aba.filhos[info["targetId"]]["url"] = info.get("url", "")

    def _ao_dialogo(self, p, sessao):
        aba = self._aba_de(sessao)
        if aba:
            aba.dialogos.append(p)
            log.info("dialogo %s: %s", p.get("type"), p.get("message", "")[:120])

    def _quadro_cache(self, aba, sessao, frame_id, url, nome, pai):
        k = (sessao, frame_id)
        q = self._quadros.get(k)
        if q is None:
            q = Quadro(aba, sessao, frame_id, url, nome, pai)
            self._quadros[k] = q
        else:
            if q.url != url:
                q._ctx = None
            q.url, q.nome, q.pai = url, nome, pai
        return q

    # ---------------------------------------------------------------- utilidades
    def nova_aba(self, url: str = "about:blank") -> Aba:
        tid = self.con.chamar("Target.createTarget", {"url": "about:blank"})["targetId"]
        aba = Aba(self, tid)
        if url != "about:blank":
            aba.ir(url)
        return aba

    def cookies(self, dominio_contem: str = "") -> list[dict]:
        cs = self.con.chamar("Storage.getCookies")["cookies"]
        return [c for c in cs if dominio_contem in c["domain"]]

    def user_agent(self) -> str:
        return self.con.chamar("Browser.getVersion")["userAgent"]

    def fechar(self):
        try:
            self.con.chamar("Browser.close", timeout=5)
        except Exception:                                     # noqa: BLE001
            pass
        self.con.fechar()
        try:
            self.proc.wait(5)
        except Exception:                                     # noqa: BLE001
            self.proc.kill()
        if self._repassador:
            self._repassador.fechar()
        if self._temp:
            shutil.rmtree(self.perfil, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.fechar()
