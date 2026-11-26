"""Descobre qual comando CDP liga navigator.webdriver. Cada caso abre um Chrome novo."""
import json, os, subprocess, sys, tempfile, time, shutil
import websocket
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def caso(nome, passos):
    d = tempfile.mkdtemp(prefix="bis_")
    p = subprocess.Popen([CHROME, f"--user-data-dir={d}", "--remote-debugging-port=0", "--no-first-run",
                          "--no-default-browser-check", "about:blank"])
    arq = os.path.join(d, "DevToolsActivePort")
    while not (os.path.exists(arq) and os.path.getsize(arq)):
        time.sleep(0.1)
    time.sleep(0.2)
    porta, cam = open(arq).read().split()[:2]
    ws = websocket.create_connection(f"ws://127.0.0.1:{porta}{cam}", suppress_origin=True)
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
    tid = next(t for t in c("Target.getTargets")["targetInfos"] if t["type"] == "page")["targetId"]
    s = None
    if "attach" in passos:
        s = c("Target.attachToTarget", targetId=tid, flatten=True)["sessionId"]
    if "discover" in passos:
        c("Target.setDiscoverTargets", discover=True)
    if "page" in passos:
        c("Page.enable", s)
    if "autoattach" in passos:
        c("Target.setAutoAttach", s, autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
    if "autoattach_browser" in passos:
        c("Target.setAutoAttach", None, autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
    c("Page.navigate", s, url="data:text/html,<p>x</p>")
    time.sleep(1.5)
    wd = c("Runtime.evaluate", s, expression="navigator.webdriver", returnByValue=True)["result"].get("value")
    print(f"{nome:40s} webdriver={wd}", flush=True)
    ws.close(); p.kill(); time.sleep(1); shutil.rmtree(d, ignore_errors=True)


for nome, passos in [("so attach", ["attach"]), ("attach+discover", ["attach", "discover"]),
                     ("attach+Page.enable", ["attach", "page"]), ("attach+autoattach(sessao da pagina)", ["attach", "autoattach"]),
                     ("attach+autoattach(navegador)", ["attach", "autoattach_browser"])]:
    caso(nome, passos)
