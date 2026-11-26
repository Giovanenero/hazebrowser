"""Porta fixa x porta 0, e pagina data: x https."""
import json, os, subprocess, time, shutil, tempfile
import httpx, websocket
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def teste(porta_arg, url):
    d = tempfile.mkdtemp(prefix="bis_")
    p = subprocess.Popen([CHROME, f"--user-data-dir={d}", f"--remote-debugging-port={porta_arg}", "--no-first-run",
                          "--no-default-browser-check", "about:blank"])
    arq = os.path.join(d, "DevToolsActivePort")
    while not (os.path.exists(arq) and os.path.getsize(arq)):
        time.sleep(0.1)
    time.sleep(0.3)
    porta = open(arq).read().split()[0]
    pg = [t for t in httpx.get(f"http://127.0.0.1:{porta}/json").json() if t["type"] == "page"][0]
    ws = websocket.create_connection(pg["webSocketDebuggerUrl"], suppress_origin=True)
    n = [0]
    def c(m, **pa):
        n[0] += 1; i = n[0]
        ws.send(json.dumps({"id": i, "method": m, "params": pa}))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == i:
                return r.get("result", r)
    c("Page.navigate", url=url); time.sleep(3)
    v = c("Runtime.evaluate", expression="[navigator.webdriver, location.href]", returnByValue=True)["result"].get("value")
    print(f"porta={porta_arg:5} {url[:30]:30s} -> {v}", flush=True)
    ws.close(); p.kill(); time.sleep(1); shutil.rmtree(d, ignore_errors=True)


for porta in ("9422", "0"):
    for url in ("https://example.com/", "data:text/html,<p>x</p>"):
        teste(porta, url)
