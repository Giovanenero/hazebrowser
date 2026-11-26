"""Repassador local para proxy com usuario e senha.

O Chrome nao aceita usuario:senha em --proxy-server. A saida usual (Fetch.enable + authRequired) pausa TODA
requisicao da pagina no CDP: mais lento, mais coisa para dar errado em iframe/worker. Aqui o Chrome fala com
127.0.0.1:<porta> sem senha e este repassador abre o tunel no proxy de cima ja com Proxy-Authorization.

- HTTPS (CONNECT host:443): pede o CONNECT ao proxy de cima com a senha e, aceito, so copia bytes (o TLS e do
  proprio Chrome, ponta a ponta; o repassador nao ve o conteudo).
- HTTP comum: injeta Proxy-Authorization no pedido e fecha a conexao no fim (sem reaproveitar), para cada
  pedido sair com a senha.
Escuta so em 127.0.0.1. A senha fica em memoria; nada e logado com ela.
"""
from __future__ import annotations

import base64
import logging
import socket
import threading
from urllib.parse import unquote, urlsplit

log = logging.getLogger("hazebrowser.proxy")


def separar(proxy: str) -> tuple[str, int, str | None, str | None]:
    """'http://usuario:senha@host:porta' ou 'host:porta:usuario:senha' -> (host, porta, usuario, senha)."""
    if "://" in proxy:
        u = urlsplit(proxy)
        return u.hostname, u.port or 80, (unquote(u.username) if u.username else None), \
            (unquote(u.password) if u.password else None)
    partes = proxy.split(":")
    if len(partes) == 4:
        return partes[0], int(partes[1]), partes[2], partes[3]
    return partes[0], int(partes[1]), None, None


class Repassador:
    def __init__(self, host: str, porta: int, usuario: str, senha: str):
        self.cima = (host, porta)
        self._auth = b"Proxy-Authorization: Basic " + base64.b64encode(f"{usuario}:{senha}".encode()) + b"\r\n"
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(128)
        self.porta = self._srv.getsockname()[1]
        self._vivo = True
        threading.Thread(target=self._aceitar, daemon=True, name=f"proxy-local-{self.porta}").start()

    @property
    def endereco(self) -> str:
        return f"http://127.0.0.1:{self.porta}"

    def fechar(self):
        self._vivo = False
        try:
            self._srv.close()
        except OSError:
            pass

    def _aceitar(self):
        while self._vivo:
            try:
                cli, _ = self._srv.accept()
            except OSError:
                return
            threading.Thread(target=self._atender, args=(cli,), daemon=True).start()

    def _atender(self, cli: socket.socket):
        cima = None
        try:
            cab, sobra = _ler_cabecalho(cli)
            if not cab:
                return
            primeira, _, resto = cab.partition(b"\r\n")
            cima = socket.create_connection(self.cima, timeout=30)
            if primeira.upper().startswith(b"CONNECT "):
                alvo = primeira.split()[1]
                cima.sendall(b"CONNECT " + alvo + b" HTTP/1.1\r\nHost: " + alvo + b"\r\n" + self._auth + b"\r\n")
                resp, extra = _ler_cabecalho(cima)
                linha = (resp or b"HTTP/1.1 502 sem resposta").split(b"\r\n", 1)[0]
                if b" 200" not in linha:
                    log.warning("proxy de cima recusou CONNECT %s: %s", alvo.decode(errors="replace"),
                                linha.decode(errors="replace"))
                    cli.sendall(linha + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                cli.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                if sobra:                                    # cliente ja mandou o inicio do TLS
                    cima.sendall(sobra)
                if extra:
                    cli.sendall(extra)
            else:
                linhas = [x for x in resto.split(b"\r\n") if x and not x.lower().startswith(
                    (b"proxy-authorization:", b"proxy-connection:", b"connection:"))]
                cima.sendall(primeira + b"\r\n" + b"\r\n".join(linhas) + b"\r\n" + self._auth +
                             b"Connection: close\r\n\r\n" + sobra)
            cli.settimeout(None)
            cima.settimeout(None)
            t = threading.Thread(target=_copiar, args=(cima, cli), daemon=True)
            t.start()
            _copiar(cli, cima)
            t.join(60)
        except OSError:
            pass
        finally:
            for s in (cli, cima):
                if s:
                    try:
                        s.close()
                    except OSError:
                        pass


def _ler_cabecalho(s: socket.socket, limite: int = 65536) -> tuple[bytes, bytes]:
    """Le ate o fim do cabecalho HTTP. Devolve (cabecalho sem o \\r\\n\\r\\n final, o que veio depois no mesmo
    pacote: inicio do corpo de um POST, ou nada)."""
    buf = b""
    while b"\r\n\r\n" not in buf:
        pedaco = s.recv(4096)
        if not pedaco:
            return buf, b""
        buf += pedaco
        if len(buf) > limite:
            break
    cab, _, sobra = buf.partition(b"\r\n\r\n")
    return cab, sobra


def _copiar(de: socket.socket, para: socket.socket):
    try:
        while True:
            d = de.recv(65536)
            if not d:
                break
            para.sendall(d)
    except OSError:
        pass
    finally:
        try:
            para.shutdown(socket.SHUT_WR)
        except OSError:
            pass
