"""Compara o que a pagina enxerga do Chrome com janela x headless (--headless=new), sem acessar sites de terceiros.

Uso: python testes/t_headless_identidade.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hazebrowser import Navegador  # noqa: E402

JS = """(async () => {
  const c = document.createElement('canvas').getContext('webgl');
  const dbg = c && c.getExtension('WEBGL_debug_renderer_info');
  let hev = null; try { hev = await navigator.userAgentData.getHighEntropyValues(['fullVersionList']); } catch (e) {}
  let perm = null; try { perm = (await navigator.permissions.query({name: 'notifications'})).state; } catch (e) {}
  return {
    userAgent: navigator.userAgent,
    marcas: (navigator.userAgentData && navigator.userAgentData.brands || []).map(b => b.brand).join(', '),
    versoes: hev && hev.fullVersionList.map(b => b.brand).join(', '),
    webdriver: navigator.webdriver,
    webgl: dbg ? c.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : null,
    tela: [screen.width, screen.height, screen.availWidth, screen.availHeight, devicePixelRatio].join('x'),
    janela: [outerWidth, outerHeight, innerWidth, innerHeight, screenX, screenY].join(','),
    plugins: navigator.plugins.length,
    idiomas: navigator.languages.join(','),
    notificacao: [typeof Notification !== 'undefined' ? Notification.permission : null, perm].join('/'),
    cores: screen.colorDepth, midia: matchMedia('(pointer: fine)').matches && matchMedia('(hover: hover)').matches,
    foco: document.hasFocus(), visivel: document.visibilityState,
    chrome_app: typeof window.chrome === 'object' && 'app' in window.chrome,
  }; })()"""


def ler(headless):
    with Navegador(headless=headless) as nav:
        # pagina https (userAgentData so existe em contexto seguro); example.com e o dominio de exemplo da IANA
        nav.aba.ir("https://example.com/")
        r = nav.aba.js(JS)
        r["ua_cabecalho_http"] = nav.user_agent()
        return r


com, sem = ler(False), ler(True)
for k in com:
    a, b = str(com[k]), str(sem[k])
    if a == b:
        print(f"igual      {k:20s} {a[:90]}")
    else:
        print(f"DIFERENTE  {k:20s}\n   janela:   {a}\n   headless: {b}")
