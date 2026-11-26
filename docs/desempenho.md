# Desempenho medido

| Cenário | Resultado |
|---|---|
| Portal com Cloudflare Turnstile real, digitação humana | ~26 s por consulta |
| Portal com Cloudflare Turnstile real, digitação rápida | ~11,5 s por consulta |
| Registro público com reCAPTCHA, 1 janela, IP direto | 13–15 s por consulta abrindo página nova; ~5 s reaproveitando a janela |
| Registro público com reCAPTCHA, 5 janelas, 5 proxies | 18,6 a 29,7 consultas por minuto, 100% de resposta |

Onde o tempo vai:

- **Página nova a cada consulta** custa caro (carregar o SPA, handshake do reCAPTCHA). Reaproveitar a mesma aba
  e só refazer a busca é muito mais rápido. **É o maior ganho disponível** (2–3×) e não custa nada de qualidade.
- **Digitação humana** acrescenta alguns segundos; a rápida elimina quase toda essa diferença.
- **Proxy estrangeiro** adiciona latência de ida e volta (ao site e ao Google do reCAPTCHA).
- O **reCAPTCHA por áudio**, quando aparece, acrescenta o tempo de baixar e transcrever o MP3.
- **Tab/Enter entre campos** é mais rápido que clicar em cada um (sem a trajetória do mouse) e, segundo
  [docs/anti-deteccao.md](anti-deteccao.md), reduz o resíduo de "comportamento" no fingerprint-scan.

Para volume, o gargalo real é a cota por IP do site, não o motor (ver [paralelo.md](paralelo.md)).

## Decompondo o custo de um clique

Medido isolando cada etapa de `Quadro.clicar` (Chrome/Edge 158, função pura, sem ruído de rede):

| Etapa | Tempo | É realismo ou burocracia? |
|---|---|---|
| `liberar()` + `esperar()` (1ª leitura da caixa) | 2–4 ms | burocracia interna |
| `_estavel()` (confirma que o elemento parou de se mexer) | 53–55 ms (antes do ajuste) | rede de segurança |
| `mouse.clicar()` (mover + pausa antes + botão apertado) | 355–830 ms | **a qualidade em si: 85–90% do tempo** |

Quase todo o tempo "lento" de uma ação **é** a simulação humana que engana o detector — não dá para encolher
isso sem abrir mão de qualidade. Também se cogitou que `aba.quadros()` (remonta a árvore de frames a cada
`aba.clicar`/`digitar`/etc.) fosse caro; medido: **~1 ms**, mesmo com um Turnstile real (iframe de outra
origem) na página. Descartado.

O que sobrou para otimizar sem custo nenhum de qualidade, porque é burocracia interna do CDP que o site nunca
vê (nenhum evento, nenhum timing observável pela página):

- `_estavel()`: intervalo de 0,05 s → 0,03 s (poupa ~20 ms por clique).
- `Quadro.esperar`, `esperar_carga`, `Aba.quadro`: intervalo de polling de 0,2–0,25 s → 0,08 s (poupa o atraso
  médio de perceber que a página/elemento já ficou pronto; mais sensível em sequências com várias esperas).

## `humano.RAPIDO`: uma pessoa rápida, não um atalho

`Estilo.rapido()` (exportado como `hazebrowser.RAPIDO`) usa a **ponta rápida da mesma faixa** já validada por
`Estilo.sortear()` — os mesmos limites, nunca além deles (ex.: `iki=0.11` é o próprio piso documentado de
"digitador rápido" usado no sorteio de qualquer identidade). Não pula pausa nenhuma; só escolhe, de propósito,
os valores de uma pessoa decidida e ágil.

Medido com a função pura (sem navegador, 200 amostras, isola só o efeito do `Estilo`):

| | PADRAO (mediana) | RAPIDO (mediana) | Ganho |
|---|---|---|---|
| Mover o mouse 50 px | 258 ms | 214 ms | 17% |
| Mover o mouse 400 px | 606 ms | 486 ms | 20% |
| Mover o mouse 800 px | 719 ms | 588 ms | 18% |
| Clique completo (mover 300 px + pausa + botão) | 777 ms | 615 ms | 21% |
| Digitar 14 caracteres, modo `humana` | 2.518 ms (180 ms/char) | 1.593 ms (114 ms/char) | 37% |

### Validação

Comparar duas variantes num detector de comportamento exige **intercalar as rodadas** (PADRAO, RAPIDO, RAPIDO,
PADRAO...), não rodar um grupo inteiro antes do outro: `Network/proxy` é um sinal do servidor sobre a rede, por
exemplo, e pode variar com o tempo (reputação de IP, carga do site) independente de qualquer coisa que o motor
faça — rodar todo o PADRAO antes de todo o RAPIDO confundiria essa deriva com o efeito do estilo.

Com as rodadas intercaladas no fingerprint-scan.com/behavior: `Network` ficou em 0 nas 6 rodadas, e `Behaviour`
saiu embaralhado entre os dois grupos — PADRAO: 5/10/5; RAPIDO: 10/5/5. Nenhuma diferença sistemática. `RAPIDO`
também passou igual a `PADRAO` nos 5 sites de detecção (`testes/t_bateria_sites.py`). Uso:

```python
from hazebrowser import Navegador, RAPIDO
with Navegador(estilo=RAPIDO) as nav:
    ...
```
