"""Compara formas de conexao: websocket direto da aba x anexar pela conexao do navegador."""
import json, os, subprocess, time, shutil, tempfile
import httpx, websocket
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def abrir():
    d = tempfile.mkdtemp(prefix="bis_")
    p = subprocess.Popen([CHROME, f"--user-data-dir={d}", "--remote-debugging-port=0", "--no-first-run",
                          "--no-default-browser-check", "about:blank"])
    arq = os.path.join(d, "DevToolsActivePort")
    while not (os.path.exists(arq) and os.path.getsize(arq)):
        time.sleep(0.1)
    time.sleep(0.2)
    porta, cam = open(arq).read().split()[:2]
    return d, p, porta, cam


def cliente(url):
    ws = websocket.create_connection(url, suppress_origin=True)
    n = [0]
    def c(m, sess=None, **pa):
        n[0] += 1; i = n[0]
        msg = {"id": i, "method": m, "params": pa}
        if sess: msg["sessionId"] = sess
        ws.send(json.dumps(msg))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == i:
                return r.get("result", r)
    return ws, c


def wd(c, s=None):
    c("Page.navigate", s, url="data:text/html,<p>x</p>"); time.sleep(1.5)
    return c("Runtime.evaluate", s, expression="navigator.webdriver", returnByValue=True)["result"].get("value")


def fim(d, p):
    p.kill(); time.sleep(1); shutil.rmtree(d, ignore_errors=True)


# 1) websocket direto da aba
d, p, porta, cam = abrir()
pg = [t for t in httpx.get(f"http://127.0.0.1:{porta}/json").json() if t["type"] == "page"][0]
ws, c = cliente(pg["webSocketDebuggerUrl"])
print("ws direto da aba                      webdriver=", wd(c)); ws.close(); fim(d, p)

# 2) websocket da aba + auto-attach na propria aba (para iframes)
d, p, porta, cam = abrir()
pg = [t for t in httpx.get(f"http://127.0.0.1:{porta}/json").json() if t["type"] == "page"][0]
ws, c = cliente(pg["webSocketDebuggerUrl"])
c("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
c("Page.enable")
print("ws da aba + autoattach + Page.enable  webdriver=", wd(c)); ws.close(); fim(d, p)

# 3) navegador: attach sem flatten
d, p, porta, cam = abrir()
ws, c = cliente(f"ws://127.0.0.1:{porta}{cam}")
tid = next(t for t in c("Target.getTargets")["targetInfos"] if t["type"] == "page")["targetId"]
s = c("Target.attachToTarget", targetId=tid, flatten=True)["sessionId"]
c("Page.navigate", s, url="data:text/html,<p>x</p>"); time.sleep(1.5)
# le pela conexao direta da aba para nao confundir
pg = [t for t in httpx.get(f"http://127.0.0.1:{porta}/json").json() if t["type"] == "page"][0]
ws2, c2 = cliente(pg["webSocketDebuggerUrl"])
print("navegador attach (lido por outra ws)  webdriver=",
      c2("Runtime.evaluate", expression="navigator.webdriver", returnByValue=True)["result"].get("value"))
ws.close(); ws2.close(); fim(d, p)

# 4) navegador: so getTargets e createTarget, depois ws da aba nova
d, p, porta, cam = abrir()
ws, c = cliente(f"ws://127.0.0.1:{porta}{cam}")
c("Target.setDiscoverTargets", discover=True)
pg = [t for t in httpx.get(f"http://127.0.0.1:{porta}/json").json() if t["type"] == "page"][0]
ws2, c2 = cliente(pg["webSocketDebuggerUrl"])
print("navegador discover + ws da aba        webdriver=", wd(c2)); ws.close(); ws2.close(); fim(d, p)
