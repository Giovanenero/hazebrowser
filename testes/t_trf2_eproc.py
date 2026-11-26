"""Teste real do motor na consulta publica do eproc do TRF2 (JFRJ e JFES), protegida pelo Cloudflare Turnstile.

Fluxo igual ao do robo de producao (TRF2/eproc/fetch_eproc.py::consultar): abre a busca, espera o Turnstile em
silencio, clica UMA vez no checkbox se nao validou (JFRJ apos 15 s, JFES apos 8 s), digita o CNJ e envia.
Sucesso = capa do processo aberta (JFRJ) ou o portal aceitar a busca sem reclamar do captcha (JFES, CNJ de outra
secao -> "nao encontrado" ja prova que o Turnstile passou).

Ritmo: o eproc aguenta ~2 consultas por IP a cada ~2 min (por portal); o teste alterna os portais e espera.
Uso: python testes/t_trf2_eproc.py [--rodadas 3] [--perfil pasta] [--saida arquivo.json]
"""
import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hazebrowser import Navegador  # noqa: E402

CAMINHO = "/eproc/externo_controlador.php?acao=processo_consulta_publica"
PORTAIS = {
    "JFRJ": {"url": "https://eproc-consulta.jfrj.jus.br" + CAMINHO, "clique_apos": 15,
             "cnjs": ["5013868-11.2025.4.02.5102", "5000977-79.2021.4.02.5107", "5010178-60.2024.4.02.5117"]},
    "JFES": {"url": "https://eproc-consulta.jfes.jus.br" + CAMINHO, "clique_apos": 8,
             "cnjs": ["5013868-11.2025.4.02.5102"]},
}
# so DOM (mundo isolado nao ve variaveis da pagina como window.bolCloudflareSucess)
JS_OK = ("document.getElementById('hdnInfraCaptcha')?.value === '1' || "
         "((document.querySelector(\"[name='cf-turnstile-response']\") || {}).value || '').length > 20")
JS_AVISO = "document.getElementById('txaInfraValidacao')?.value || ''"
SEL_WIDGET = "div.cf-turnstile, [data-sitekey], iframe[src*='challenges.cloudflare']"


def e_429(aba) -> bool:
    t = (aba.js("document.title") or "").lower()
    return "too many requests" in t or "(429)" in t


def consulta(portal: str, cnj: str, perfil: str | None, digitacao: str = "humana") -> dict:
    p = PORTAIS[portal]
    r = {"portal": portal, "cnj": cnj, "turnstile": None, "clicou": False, "resultado": None, "digitacao": digitacao}
    t0 = time.time()
    with Navegador(perfil=perfil, digitacao=digitacao) as nav:
        aba = nav.aba
        r["chrome_s"] = round(time.time() - t0, 1)
        t1 = time.time()
        # 'interactive': o 'complete' so chega quando o iframe do Cloudflare termina (~30 s), e o token sai antes
        aba.ir(p["url"], esperar="interactive")
        r["abrir_s"] = round(time.time() - t1, 1)
        if e_429(aba):
            r["resultado"] = "429"
            return r
        while True:                                          # espera passiva, depois 1 clique
            try:
                if aba.js(JS_OK):
                    break
            except Exception:                                # noqa: BLE001
                pass
            dt = time.time() - t1
            if dt > 60:
                r["turnstile"] = "timeout"
                aba.captura(os.path.join(os.environ.get("MOTOR_SAIDA", "."), f"trf2_{portal}_{int(t0)}.png"))
                return r
            if not r["clicou"] and time.time() - t1 > p["clique_apos"]:
                try:
                    c = aba.principal.caixa(SEL_WIDGET, rolar=True)
                except Exception:                            # noqa: BLE001  (widget ainda nao desenhado)
                    c = None
                if c and c["w"] > 0:
                    aba.mouse.clicar(c["x"] + min(30, c["w"] / 2), c["y"] + c["h"] / 2)
                    r["clicou"] = True
            elif random.random() < 0.1:
                aba.mouse.passear(n=1)
            time.sleep(0.25)
        r["turnstile"] = "ok"
        r["turnstile_s"] = round(time.time() - t1, 1)

        campo = aba.js("(() => { const e = document.querySelector(\"input[id^='txtNum']\"); return e ? e.id : null })()")
        if not campo:
            r["resultado"] = "form_sem_campo"
            return r
        humana = digitacao == "humana"
        if humana:
            time.sleep(random.uniform(0.6, 1.4))
        t3 = time.time()
        aba.digitar("#" + campo, cnj)
        r["digitar_s"] = round(time.time() - t3, 1)
        if humana:
            time.sleep(random.uniform(0.4, 1.0))
        aba.clicar("#sbmNovo")
        t2 = time.time()
        while time.time() - t2 < 40:
            time.sleep(1)
            try:
                txt = aba.js("document.body ? document.body.innerText : ''") or ""
                if e_429(aba):
                    r["resultado"] = "429"
                    break
                if cnj in txt and "autua" in txt.lower():
                    r["resultado"] = "capa_aberta"
                    break
                if any(s in txt.lower() for s in ("não encontrado", "nao encontrado", "nenhum registro encontrado")):
                    r["resultado"] = "nao_encontrado"
                    break
                aviso = aba.js(JS_AVISO) or ""
                if aviso:
                    r["resultado"] = "captcha_recusado" if "captcha" in aviso.lower() else "aviso"
                    r["aviso"] = aviso[:120]
                    break
            except Exception:                                # noqa: BLE001  (pagina trocando de documento)
                pass
        else:
            r["resultado"] = "sem_resposta"
            r["url_final"] = aba.url
            r["texto"] = (aba.js("document.body ? document.body.innerText : ''") or "")[:600]
            aba.captura(os.path.join(os.environ.get("MOTOR_SAIDA", "."), f"trf2_{portal}_sem_resposta_{int(t0)}.png"))
        r["resposta_s"] = round(time.time() - t2, 1)
        r["total_s"] = round(time.time() - t0, 1)
        r["dialogos"] = [d.get("message", "")[:80] for d in aba.dialogos]
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=3)
    ap.add_argument("--perfil")
    ap.add_argument("--intervalo", type=float, default=70)
    ap.add_argument("--saida")
    ap.add_argument("--so", choices=list(PORTAIS))
    ap.add_argument("--digitacao", default="humana", choices=["humana", "rapida"])
    a = ap.parse_args()
    fila = []
    if a.so:
        fila = [(a.so, PORTAIS[a.so]["cnjs"][i % len(PORTAIS[a.so]["cnjs"])]) for i in range(a.rodadas)]
    for i in range(0 if a.so else a.rodadas):
        fila.append(("JFRJ", PORTAIS["JFRJ"]["cnjs"][i % 3]))
        if i < 2:
            fila.append(("JFES", PORTAIS["JFES"]["cnjs"][0]))
    res, ultimo = [], {}
    for portal, cnj in fila:
        espera = ultimo.get(portal, 0) + a.intervalo - time.time()
        if espera > 0:
            time.sleep(espera)
        ultimo[portal] = time.time()
        try:
            r = consulta(portal, cnj, a.perfil, a.digitacao)
        except Exception as e:                               # noqa: BLE001
            r = {"portal": portal, "cnj": cnj, "erro": f"{type(e).__name__}: {e}"[:300]}
        res.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    if a.saida:
        json.dump(res, open(a.saida, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
