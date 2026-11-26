"""Uso básico: abre uma página, preenche um formulário e lê o resultado.

Rode de qualquer lugar depois de instalar (`pip install -e .`), ou aponte o PYTHONPATH para a raiz do repo.
"""
from hazebrowser import Navegador


def main():
    with Navegador(digitacao="humana") as nav:   # ou digitacao="rapida"
        aba = nav.aba
        aba.ir("https://example.com/")
        print("título:", aba.js("document.title"))

        # Em um formulário real seria assim:
        # aba.digitar("#documento", "12345678900")   # campo com máscara funciona
        # aba.teclado.tecla("Tab")
        # aba.selecionar("#tipo", texto="Opção A")
        # aba.clicar("button[type=submit]")
        # aba.esperar("#resultado")
        # print(aba.texto("#resultado"))


if __name__ == "__main__":
    main()
