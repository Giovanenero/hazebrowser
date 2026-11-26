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
import os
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


GATEWAY_MODEM_PADRAO = "192.168.100.1"    # gateway padrao de varios modems 4G/LTE USB; ajustavel por ambiente


def ip_local_para(destino: str) -> str:
    """IP local que o Windows usa para chegar em `destino` (ex.: o gateway do modem). Nao envia nada: um socket
    UDP 'conectado' so escolhe a rota."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((destino, 9))
        return s.getsockname()[0]


def resolver_saida(saida: str) -> str:
    """'modem' -> IP local da interface do modem 4G (gateway em HAZE_MODEM_GATEWAY, padrao
    GATEWAY_MODEM_PADRAO); 'via:<gateway>' -> IP local na rede desse gateway; um IP -> ele mesmo."""
    if saida == "modem":
        gateway = os.environ.get("HAZE_MODEM_GATEWAY", GATEWAY_MODEM_PADRAO)
        ip = ip_local_para(gateway)
        prefixo = ".".join(gateway.split(".")[:3])
        if not ip.startswith(prefixo + "."):
            raise OSError(f"modem 4G nao encontrado: a rota para {gateway} sai por {ip} "
                          f"(se o gateway do seu modem for outro, defina HAZE_MODEM_GATEWAY)")
        return ip
    if saida.startswith("via:"):
        return ip_local_para(saida[4:])
    return saida


class SaidaLocal:
    """Proxy local sem proxy de cima: abre cada conexao do navegador presa ao IP local `ip_saida` (ex.: o da
    interface do modem 4G). So o navegador sai por ali; o resto da maquina segue a rota padrao do Windows.

    O Windows usa o modelo 'strong host' para envio: socket preso a um IP sai pela interface dona dele, desde que
    ela tenha rota (o modem tem gateway proprio). O DNS continua sendo o do sistema; o site so ve o IP de saida.
    HTTPS vai em tunel (CONNECT): o TLS e do proprio Chrome, ponta a ponta."""

    def __init__(self, ip_saida: str):
        self.ip_saida = ip_saida
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(128)
        self.porta = self._srv.getsockname()[1]
        self._vivo = True
        threading.Thread(target=self._aceitar, daemon=True, name=f"saida-local-{self.porta}").start()

    endereco = Repassador.endereco
    fechar = Repassador.fechar
    _aceitar = Repassador._aceitar

    def _conectar(self, host: str, porta: int) -> socket.socket:
        return socket.create_connection((host, porta), timeout=30, source_address=(self.ip_saida, 0))

    def _atender(self, cli: socket.socket):
        cima = None
        try:
            cab, sobra = _ler_cabecalho(cli)
            if not cab:
                return
            primeira, _, resto = cab.partition(b"\r\n")
            partes = primeira.split()
            if len(partes) < 3:
                return
            metodo, alvo, versao = partes[0], partes[1].decode(errors="replace"), partes[2]
            if metodo.upper() == b"CONNECT":
                host, _, porta = alvo.rpartition(":")
                try:
                    cima = self._conectar(host.strip("[]"), int(porta or 443))
                except OSError as e:
                    log.warning("saida %s: CONNECT %s falhou: %s", self.ip_saida, alvo, e)
                    cli.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                cli.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                if sobra:
                    cima.sendall(sobra)
            else:
                u = urlsplit(alvo)                              # proxy HTTP: a linha traz a URL inteira
                caminho = (u.path or "/") + (f"?{u.query}" if u.query else "")
                cima = self._conectar(u.hostname, u.port or 80)
                linhas = [x for x in resto.split(b"\r\n") if x and not x.lower().startswith(
                    (b"proxy-authorization:", b"proxy-connection:", b"connection:"))]
                cima.sendall(metodo + b" " + caminho.encode() + b" " + versao + b"\r\n" + b"\r\n".join(linhas) +
                             b"\r\nConnection: close\r\n\r\n" + sobra)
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
