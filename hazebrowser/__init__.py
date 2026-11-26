"""hazebrowser: webdriver proprio sobre o Chrome instalado (CDP direto, sem Runtime.enable)."""
from .nucleo import Aba, ErroCDP, Mouse, Navegador, Quadro, Teclado, Tempo
from .teclado import Layout

__all__ = ["Navegador", "Aba", "Quadro", "Mouse", "Teclado", "Layout", "ErroCDP", "Tempo"]
