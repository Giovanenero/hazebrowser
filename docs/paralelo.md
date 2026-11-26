# Rodar várias sessões em paralelo

No modo CDP, várias sessões convivem sem disputa por mouse ou teclado (os eventos entram por dentro de cada
Chrome, não pelo cursor físico). O modo sistema, não: ele usa o cursor real, então é **uma por vez** por desktop
do Windows.

## Padrão

Uma `Navegador` por thread — cada uma com seu Chrome, perfil e websocket:

```python
import threading
from hazebrowser import Navegador

def trabalhar(proxy, posicao, itens):
    with Navegador(proxy=proxy, posicao=posicao) as nav:
        for item in itens:
            nav.aba.ir(...)
            ...

threads = [threading.Thread(target=trabalhar, args=(p, (i*300, 0), lote))
           for i, (p, lote) in enumerate(zip(proxies, lotes))]
for t in threads: t.start()
for t in threads: t.join()
```

- As flags contra janela coberta mantêm todas respondendo mesmo empilhadas.
- `posicao=(x, y)` espalha as janelas na tela.

## O limite costuma ser o site, não o motor

Na prática, quem limita a vazão é a **cota por IP** do site, não o motor. Mais janelas no mesmo IP só fazem a
cota acabar mais rápido. O que multiplica a vazão é ter **mais IPs** (proxies), cada um fazendo menos.

Regra de bolso observada em um registro público com reCAPTCHA + limite por IP: poucas consultas por minuto por
IP passam sem desafio; em rajada, o IP ganha reputação ruim, o reCAPTCHA passa a exigir desafio em quase tudo e
o site responde `429`. A reputação é guiada pelo **ritmo**, não é uma marca fixa no IP: uma pausa de 1–2 minutos
costuma devolver a nota boa. Para volume de verdade: mais IPs ou pausas entre blocos.

## Modo sistema em paralelo

Como o modo sistema usa o cursor real, só roda uma sessão por **desktop do Windows**. Para paralelizar com o
realismo do modo sistema, cada sessão precisa de um desktop isolado próprio (máquinas distintas, VMs ou sessões
separadas) — pesado. Para volume, o modo CDP já roda em paralelo na mesma máquina e costuma bastar.
