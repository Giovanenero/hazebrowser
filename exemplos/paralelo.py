"""Várias janelas ao mesmo tempo (modo CDP), cada uma no seu proxy.

As saídas vêm de variáveis de ambiente PROXY_01, PROXY_02... (host:porta:usuario:senha) ou None (direto).
O limite prático costuma ser a cota por IP do site, não o motor: mais IPs rendem mais que mais janelas.
"""
import os
import threading

from hazebrowser import Navegador

PROXIES = [os.environ.get(f"PROXY_0{i}") for i in range(1, 6)]   # None = sai direto


def trabalhar(indice, proxy, itens):
    with Navegador(proxy=proxy, posicao=(indice * 320, 0)) as nav:
        for item in itens:
            nav.aba.ir("https://example.com/")
            titulo = nav.aba.js("document.title")
            print(f"[janela {indice}] {item} -> {titulo}", flush=True)


def main():
    lotes = [[f"item-{indice}-{k}" for k in range(3)] for indice in range(len(PROXIES))]
    threads = [threading.Thread(target=trabalhar, args=(i, p, lote))
               for i, (p, lote) in enumerate(zip(PROXIES, lotes))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
