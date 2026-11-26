"""Coerencia entre o IP de saida e o que o navegador diz de si (fuso e idioma).

Antibot compara o pais do IP com o fuso horario do navegador (Intl/Date) e, com menos peso, com o idioma. Proxy
dos EUA com relogio de Sao Paulo e sinal classico de proxy. Este modulo so CONFERE; quem muda e a identidade
(fuso=/idioma= no Navegador).

O pais do IP vem de https://www.cloudflare.com/cdn-cgi/trace, aberto numa aba nova do proprio navegador (mesmo
proxy, mesmo IP de saida que o site ve). E opcional: verificar(nav, consultar_saida=False, pais="BR") nao sai na rede.
"""
from __future__ import annotations

import logging

log = logging.getLogger("hazebrowser")

URL_SAIDA = "https://www.cloudflare.com/cdn-cgi/trace"

_BR = ["America/Sao_Paulo", "America/Bahia", "America/Fortaleza", "America/Recife", "America/Belem",
       "America/Manaus", "America/Cuiaba", "America/Campo_Grande", "America/Porto_Velho", "America/Boa_Vista",
       "America/Rio_Branco", "America/Araguaina", "America/Maceio", "America/Santarem", "America/Noronha",
       "America/Eirunepe"]
_US = ["America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Phoenix",
       "America/Anchorage", "America/Detroit", "America/Boise", "America/Indiana/", "America/Kentucky/",
       "America/North_Dakota/", "America/Juneau", "America/Adak", "Pacific/Honolulu"]

# pais -> (idiomas esperados (prefixo), fusos possiveis (nome exato ou prefixo terminado em '/'))
PAISES: dict[str, tuple[list[str], list[str]]] = {
    "BR": (["pt"], _BR),
    "PT": (["pt"], ["Europe/Lisbon", "Atlantic/Madeira", "Atlantic/Azores"]),
    "US": (["en", "es"], _US),
    "CA": (["en", "fr"], ["America/Toronto", "America/Vancouver", "America/Edmonton", "America/Winnipeg",
                          "America/Halifax", "America/St_Johns", "America/Regina", "America/Montreal",
                          "America/Moncton", "America/Whitehorse"]),
    "MX": (["es"], ["America/Mexico_City", "America/Monterrey", "America/Cancun", "America/Tijuana",
                    "America/Chihuahua", "America/Hermosillo", "America/Mazatlan", "America/Merida",
                    "America/Matamoros", "America/Bahia_Banderas"]),
    "AR": (["es"], ["America/Argentina/", "America/Buenos_Aires"]),
    "CL": (["es"], ["America/Santiago", "America/Punta_Arenas", "Pacific/Easter"]),
    "CO": (["es"], ["America/Bogota"]),
    "PE": (["es"], ["America/Lima"]),
    "UY": (["es"], ["America/Montevideo"]),
    "PY": (["es"], ["America/Asuncion"]),
    "ES": (["es", "ca", "gl", "eu"], ["Europe/Madrid", "Atlantic/Canary", "Africa/Ceuta"]),
    "GB": (["en"], ["Europe/London"]),
    "IE": (["en", "ga"], ["Europe/Dublin"]),
    "FR": (["fr"], ["Europe/Paris"]),
    "DE": (["de"], ["Europe/Berlin", "Europe/Busingen"]),
    "IT": (["it"], ["Europe/Rome"]),
    "NL": (["nl"], ["Europe/Amsterdam"]),
    "JP": (["ja"], ["Asia/Tokyo"]),
}

_JS_AMBIENTE = """(() => ({fuso: Intl.DateTimeFormat().resolvedOptions().timeZone,
  deslocamento_min: new Date().getTimezoneOffset(), idioma: navigator.language, idiomas: navigator.languages}))()"""


def saida(nav, timeout: float = 30) -> dict:
    """IP e pais de saida, vistos de fora (aba nova pelo mesmo proxy). {'ip': ..., 'pais': 'BR', ...}"""
    aba = nav.nova_aba()
    try:
        aba.ir(URL_SAIDA, timeout=timeout)
        txt = aba.texto("body") or ""
    finally:
        aba.fechar()
    campos = dict(linha.split("=", 1) for linha in txt.splitlines() if "=" in linha)
    return {"ip": campos.get("ip"), "pais": campos.get("loc"), "colo": campos.get("colo")}


def ambiente(aba) -> dict:
    """O que a pagina ve: fuso, deslocamento e idiomas (lido no mundo isolado; mesmo valor que a pagina le)."""
    return aba.js(_JS_AMBIENTE)


def _fuso_ok(fuso: str, esperados: list[str]) -> bool:
    return any(fuso == e or (e.endswith("/") and fuso.startswith(e)) for e in esperados)


def verificar(nav, consultar_saida: bool = True, pais: str | None = None) -> dict:
    """Confere fuso e idioma contra o pais do IP de saida.
    Devolve {'ok': bool, 'problemas': [...], 'avisos': [...], 'saida': {...}, 'ambiente': {...}}.
    problema = sinal forte (fuso de outro pais); aviso = sinal fraco (idioma estrangeiro existe de verdade)."""
    sai = saida(nav) if consultar_saida else {}
    pais = (pais or sai.get("pais") or "").upper()
    amb = ambiente(nav.aba)
    problemas, avisos = [], []
    if not pais:
        avisos.append("pais de saida desconhecido; nada a comparar")
    elif pais not in PAISES:
        avisos.append(f"pais {pais} fora da tabela de coerencia (hazebrowser/coerencia.py: PAISES)")
    else:
        idiomas, fusos = PAISES[pais]
        if not _fuso_ok(amb["fuso"], fusos):
            sugestao = fusos[0] if not fusos[0].endswith("/") else fusos[0] + "..."
            problemas.append(f"fuso {amb['fuso']} nao e de {pais} (ex.: fuso={sugestao!r})")
        lang = (amb.get("idioma") or "").split("-")[0].lower()
        if lang not in idiomas:
            avisos.append(f"idioma {amb.get('idioma')} incomum em {pais} (ex.: idioma={idiomas[0]!r})")
    r = {"ok": not problemas, "problemas": problemas, "avisos": avisos, "pais": pais or None, "saida": sai,
         "ambiente": amb}
    for p in problemas:
        log.warning("coerencia: %s", p)
    return r
