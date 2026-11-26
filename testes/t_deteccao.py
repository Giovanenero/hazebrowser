"""Bateria de deteccao com o motor completo: abre, mexe o mouse, rola, clica, digita, e le o veredito.
Uso: python testes/t_deteccao.py [--sem-page-enable]"""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hazebrowser import Navegador

pe = "--sem-page-enable" not in sys.argv
with Navegador(page_enable=pe) as nav:
    aba = nav.aba
    aba.ir("https://deviceandbrowserinfo.com/are_you_a_bot")
    aba.mouse.mover(400, 300); aba.mouse.rolar(300); aba.mouse.mover(700, 500); aba.mouse.rolar(-300)
    # usa a caixa de busca do topo: clica e digita (exercita Input.*)
    try:
        aba.digitar("input[type=search], input[name=ip], input", "8.8.8.8", timeout=5)
    except Exception as e:
        print("sem campo para digitar:", e)
    t0 = time.time()
    txt = aba.esperar_js("(() => { const t = document.body.innerText; return /\"isBot\"/.test(t) ? t : null })()", timeout=60)
    j = json.loads(re.search(r'\{\s*"isBot".*?\}\s*\}', txt, re.S).group(0))
    sinais = [k for k, v in j["details"].items() if v]
    jan = aba.js("[outerWidth, outerHeight, innerWidth, innerHeight, devicePixelRatio, navigator.languages, navigator.webdriver]")
    print(json.dumps({"page_enable": pe, "isBot": j["isBot"], "sinais": sinais, "janela": jan}, ensure_ascii=False))
