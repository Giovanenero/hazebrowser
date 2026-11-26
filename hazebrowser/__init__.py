"""hazebrowser: webdriver proprio sobre o Chrome instalado (CDP direto, sem Runtime.enable)."""
from . import coerencia
from .humano import PADRAO, RAPIDO, Estilo
from .identidade import Identidade
from .nucleo import Aba, ErroCDP, Mouse, Navegador, Quadro, Teclado, Tempo, achar_executavel
from .teclado import Layout

__all__ = ["Navegador", "Aba", "Quadro", "Mouse", "Teclado", "Layout", "ErroCDP", "Tempo", "Identidade", "Estilo",
           "PADRAO", "RAPIDO", "coerencia", "achar_executavel"]
