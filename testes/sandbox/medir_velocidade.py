"""Mede a velocidade do Chrome dentro do Sandbox (ou de qualquer maquina): abrir, quadros por segundo e resposta ao mouse.

Roda cada variante de flags de GPU: no Sandbox a vGPU trava o Chrome (0,1 quadro/s) e --disable-gpu expoe
"Microsoft Basic Render Driver" no WebGL; as outras variantes tentam manter a placa real sem travar.
Uso: python medir_velocidade.py [saida.json]
"""
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from hazebrowser import Navegador  # noqa: E402

PAGINA = "data:text/html,<body style='height:3000px'><h1>teste</h1></body>"
FPS = """(async () => { let n = 0; const t0 = performance.now();
  await new Promise(r => { function f() { n++; if (performance.now() - t0 < 2000) requestAnimationFrame(f); else r(); }
                           requestAnimationFrame(f); });
  return n / ((performance.now() - t0) / 1000); })()"""


def medir(args):
    r = {"args": args}
    t = time.perf_counter()
    with Navegador(args=args) as nav:
        r["abrir_s"] = round(time.perf_counter() - t, 2)
        aba = nav.aba
        t = time.perf_counter()
        aba.ir(PAGINA)
        r["carregar_s"] = round(time.perf_counter() - t, 2)
        r["fps"] = round(aba.js(FPS), 1)
        lat = []
        for i in range(40):
            t = time.perf_counter()
            aba.saida.mover(100 + i * 5, 200 + i * 3)
            lat.append((time.perf_counter() - t) * 1000)
        r["mouse_ms_mediana"] = round(statistics.median(lat), 1)
        r["mouse_ms_max"] = round(max(lat), 1)
        r["webgl"] = aba.js("(() => { const c = document.createElement('canvas').getContext('webgl');"
                            " const d = c && c.getExtension('WEBGL_debug_renderer_info');"
                            " return d ? c.getParameter(d.UNMASKED_RENDERER_WEBGL) : null })()")
        r["nucleos"] = aba.js("navigator.hardwareConcurrency")
    return r


res = []
VARIANTES = ([], ["--disable-gpu"], ["--disable-gpu-compositing"], ["--force_low_power_gpu"],
             ["--force_low_power_gpu", "--disable-gpu-compositing"])
for args in VARIANTES:
    try:
        res.append(medir(args))
    except Exception as e:                                   # noqa: BLE001
        res.append({"args": args, "erro": f"{type(e).__name__}: {e}"[:300]})
    print(json.dumps(res[-1], ensure_ascii=False), flush=True)
if len(sys.argv) > 1:
    json.dump(res, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
