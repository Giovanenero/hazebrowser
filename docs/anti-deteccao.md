# Regras anti-detecção

Cada regra foi medida contra detectores reais (fingerprint-scan.com/behavior, Sannysoft, CreepJS, BrowserScan,
BotD) e contra antibots em produção (Cloudflare Turnstile, reCAPTCHA).

| Regra | Por quê |
|---|---|
| Nunca chamar `Runtime.enable` | é o principal sinal que os detectores usam para enxergar automação por CDP |
| JavaScript só em mundo isolado | a página não vê nenhuma variável ou função do motor |
| Porta de depuração sorteada, nunca 0 | com `--remote-debugging-port=0` o Chrome 157 liga `navigator.webdriver=true` |
| Sem emulação de tela, idioma ou user-agent | emulação deixa resíduos (escala `1,0000000149`, worker com outro idioma) |
| Mouse com `force=0.5` com botão apertado | o mouse real dá `pressure=0.5`; o CDP dá 0 se não pedir |
| Teclado no layout real do Windows | o site lê o layout; no ABNT2, `ç` sai da tecla `Semicolon` e acento é tecla morta |
| Flags contra janela coberta | coberta, a página fica `hidden` e cada evento do CDP leva ~5 s |
| Foco emulado no modo CDP | digitar numa página sem foco (`document.hasFocus()` falso) não acontece com gente |
| WebRTC restrito ao proxy (quando há proxy) | IP do WebRTC diferente do IP de saída é sinal clássico de proxy |
| Fuso só emulado quando pedido (`fuso=`), e coerente com o IP | a variável `TZ` não funciona no Windows; a emulação passou nos 5 detectores e ficou igual em página, iframe e worker, mas fuso de outro país custa +15 no fingerprint-scan ([identidades.md](identidades.md)) |
| Edge sempre com `--disable-sync` e sem login implícito | sem isso, o Edge entra sozinho na conta do Windows (3 de 3 perfis novos) |

## O mundo isolado

Todo JavaScript do motor roda num mundo isolado criado com `Page.createIsolatedWorld`: ele vê o mesmo DOM da
página, mas a página não vê nada dele. A **única** exceção é `aba.js_pagina(expr)`, que lê o mundo da página
(para pegar uma global como `window.__NEXT_DATA__`). Como um getter armadilhado poderia notar a leitura, use
`js_pagina` só para ler resultado **depois** da parte sensível da interação.

## Resultados medidos

- fingerprint-scan/behavior: de 40 para **0–5** com janela normal.
- Sannysoft, CreepJS, BrowserScan, BotD: **sem alerta**.
- Cloudflare Turnstile real (um portal público protegido por Turnstile): validou sozinho, sem clique.
- Resíduo: ainda sobram ~5 pontos de "comportamento" no fingerprint-scan quando o motor clica em cada campo; com
  Tab/Enter quase zera. A regra exata do detector não foi identificada.
