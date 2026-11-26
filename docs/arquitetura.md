# Arquitetura

Como as peças se encaixam e por quê.

## Visão em uma figura

```
Navegador  ── abre o chrome.exe com uma porta de depuração sorteada
  │           e mantém UM websocket (Conexao) para o navegador inteiro
  └─ Aba   ── uma página (target "page"); sessão CDP própria
  │           tem Mouse, Teclado e uma Saída de entrada (CDP ou sistema)
  └─ Quadro ── um frame (o principal ou um iframe)
               mundo isolado próprio para o JavaScript do motor
```

| Arquivo | Papel |
|---|---|
| `hazebrowser/nucleo.py` | `Conexao`, `Navegador`, `Aba`, `Quadro`, `Mouse`, `Teclado`, saídas `SaidaCDP` e `SaidaSistema` |
| `hazebrowser/humano.py` | gera os **planos** de movimento e digitação (pontos e tempos); não executa nada |
| `hazebrowser/identidade.py` | `Identidade`: perfil, proxy, idioma, fuso, janela, navegador e semente do estilo, salvos em JSON |
| `hazebrowser/coerencia.py` | confere fuso e idioma contra o país do IP de saída |
| `hazebrowser/teclado.py` | layout real do teclado do Windows (ABNT2 etc.): cada caractere vira as teclas físicas certas |
| `hazebrowser/sistema.py` | entrada pelo Windows (`SendInput`): cursor e teclado reais |
| `hazebrowser/proxy_local.py` | repassador local para proxy com usuário e senha |
| `hazebrowser/turnstile.py` | Turnstile do Cloudflare: espera o token e, se precisar, um clique |
| `hazebrowser/recaptcha.py` | reCAPTCHA v2: clique na caixinha e, se vier desafio de imagens, desafio de áudio |

## Conexao — o websocket

- **Um** websocket por navegador. As sessões de cada aba e de cada iframe são **multiplexadas** nele (modo
  `flatten`): cada mensagem leva o `sessionId`.
- `chamar(metodo, params, sessao)` envia um comando e espera a resposta com o mesmo `id`.
- `ouvir(evento, callback)` registra quem trata cada evento do CDP.
- **Duas threads**: uma lê o websocket, outra despacha os eventos para os callbacks. Isso é essencial. Enquanto
  os callbacks rodavam na thread de leitura, um callback que precisava fazer uma chamada (por exemplo, ligar o
  auto-attach num iframe novo) ficava esperando uma resposta que só a própria thread bloqueada poderia ler — e
  **toda página com iframe de outra origem (Cloudflare, reCAPTCHA) travava 30 s**. A fila de eventos resolveu.

## Navegador — abre o Chrome

Ao criar um `Navegador`, o motor:

1. Sorteia uma **porta de depuração livre** (nunca a porta 0: com `--remote-debugging-port=0` o Chrome 157 liga
   `navigator.webdriver=true`).
2. Usa um **perfil temporário** (apagado ao fechar) ou a pasta passada em `perfil=`.
3. Liga flags que impedem a página de "dormir" quando a janela está coberta — sem elas, janela coberta vira
   `visibilityState=hidden` e cada evento de entrada leva ~5 s. É isso que viabiliza várias janelas em paralelo.
4. Aplica o proxy (com senha, via repassador) e restringe o WebRTC ao proxy.
5. Conecta no websocket, liga a descoberta de alvos e o auto-attach, e cria a primeira `Aba`.

Variáveis de ambiente, para ajustar por máquina sem mexer no código:

- `HAZE_SEM_PROXY=1`: sai direto, ignorando o proxy anunciado pela rede (WPAD). Útil em VM/Sandbox de rede
  corporativa, onde o proxy pede login de domínio.
- `HAZE_ARGS_EXTRA="..."`: flags extras do Chrome (ex.: no Windows Sandbox,
  `--force_low_power_gpu --disable-gpu-compositing` destrava a vGPU).
- `HAZE_MODEM_GATEWAY`: gateway do modem 4G usado por `Navegador(saida="modem")`, se for diferente do padrão
  (`192.168.100.1`, comum em modems 4G/LTE USB). Ver [proxy.md](proxy.md).

## Aba — uma página

- Sessão própria anexada ao alvo da página.
- `Page.enable` (eventos de carga e de diálogo `alert/confirm`) e, no modo CDP, **foco emulado**: a página se vê
  com foco mesmo com outra janela na frente (teclado chegando numa página sem foco não acontece com gente).
- **Auto-attach**: todo iframe de outro processo (por exemplo, google.com dentro de outro site) vira uma sessão
  filha, registrada em `aba.filhos`.
- `quadros()` lista todos os frames: os do processo da página e os de outro processo. O Chrome **não** lista os
  iframes de outro processo na árvore de frames da página; eles entram pelo auto-attach, pendurados no frame pai.

## Quadro — um frame

- Cada frame tem um **mundo isolado** (`Page.createIsolatedWorld`): o JavaScript do motor roda ali, vê o mesmo
  DOM, mas a página não enxerga nenhuma variável ou função dele.
- `elemento(seletor)` procura no DOM normal, em shadow DOM aberto e, se não achar, em **shadow DOM fechado** pelo
  domínio DOM (sem tocar no JavaScript da página).
- `caixa(seletor)` dá a posição do elemento **em coordenadas da janela**, somando o deslocamento de cada iframe
  pai. É isso que permite clicar dentro de iframe de outra origem.

## Ciclo de vida

```python
with Navegador() as nav:     # abre o Chrome
    ...                       # usa nav.aba, abas e quadros
# ao sair do with: Browser.close, fecha o websocket, encerra o processo,
# fecha o repassador de proxy e apaga o perfil temporário
```

Sem o `with`, chame `nav.fechar()` no fim.
