# Identidades

Uma `Identidade` junta tudo o que pode variar **de verdade** entre sessões e guarda isso para ser sempre igual:
perfil, proxy, idioma, fuso, janela, navegador e o **jeito de mexer e digitar**. É a resposta do hazebrowser ao
ponto forte de navegadores modificados como o Camoufox (várias identidades na mesma máquina), sem falsificar o
fingerprint.

```python
from hazebrowser import Identidade, Navegador, coerencia

ident = Identidade.carregar_ou_criar("cliente_07", proxy="env:PROXY_07", idioma="pt-BR",
                                     fuso="America/Sao_Paulo", navegador="chrome")
with Navegador(identidade=ident) as nav:
    print(coerencia.verificar(nav))     # IP x fuso x idioma
    nav.aba.ir("https://exemplo.com")
```

Fica salva em `<raiz>/cliente_07/identidade.json`, com o perfil do navegador em `<raiz>/cliente_07/perfil`. A
`raiz` é `HAZE_IDENTIDADES` ou `~/.hazebrowser/identidades`.

## O que cada camada faz

| Camada | Como | Real ou emulado |
|---|---|---|
| Perfil (cookies, storage, histórico) | pasta própria e persistente | real |
| IP | proxy fixo (`"env:VAR"` para a senha não ficar no JSON) | real |
| Idioma | `--lang` (página, worker e `accept-language` iguais) | real |
| Fuso | `Emulation.setTimezoneOverride` em cada página e iframe | **emulado** (ver abaixo) |
| Janela | sorteada uma vez dentro da área útil da tela (35% "maximizada") | real |
| Navegador | Chrome ou Edge, cada um com a própria marca | real |
| Estilo | `Estilo.sortear(semente)`: velocidade, tremor, ritmo de digitação, onde clica | comportamento |

**Não muda** entre identidades na mesma máquina: canvas, WebGL (a placa de vídeo), áudio, fontes, núcleos,
memória. É o hardware real, e o motor não o falsifica. Um site que liga contas pelo hash do hardware vê a mesma
máquina. Para separar isso, use máquinas diferentes (VM e Sandbox deixam rastros; ver
[headless-e-vm.md](headless-e-vm.md)).

## Fuso: por que é emulado

A variável `TZ` no processo **não funciona no Windows**: Chrome e Edge 158 continuaram em `America/Sao_Paulo` com
`TZ=America/New_York` e com `TZ=Asia/Tokyo`, porque o ICU lê o fuso do Windows. Sobra a emulação do CDP, que vai
contra a regra de não emular. Por isso:

- só é ligada quando se passa `fuso=`; sem isso, nada é emulado;
- foi medida antes de entrar.

| Onde o site lê | Resultado com `fuso="America/New_York"` |
|---|---|
| Página (`Intl`, `Date`) | `America/New_York`, deslocamento 300, "Eastern Standard Time" |
| Worker dedicado | igual |
| Iframe de outra origem (sessão própria) e o worker dele | igual |
| Sannysoft, CreepJS, BrowserScan, BotD, deviceandbrowserinfo | sem alerta |
| fingerprint-scan: iframe, worker e `accept-language` | coerentes entre si |

Use `fuso=` **só para alinhar o relógio ao país do proxy**. Com um IP do Brasil, o fuso de Nova York custou
**+15 na categoria Browser** do fingerprint-scan, nas 3 de 3 rodadas. É o sinal que `coerencia.verificar` aponta.

## Coerência

`coerencia.verificar(nav)` abre `https://www.cloudflare.com/cdn-cgi/trace` numa aba nova, pelo mesmo proxy, para
saber o país de saída. Depois compara esse país com o fuso e o idioma que a página vê:

- **problema**: fuso de outro país (sinal forte);
- **aviso**: idioma incomum no país (sinal fraco, porque existe gente que usa o navegador em inglês).

Medido com IP do Brasil:

| Identidade | Resultado |
|---|---|
| `fuso="America/New_York"`, `idioma="en-US"` | `ok: false`, com problema de fuso e aviso de idioma |
| `fuso="America/Sao_Paulo"`, `idioma="pt-BR"` | `ok: true` |

Para não sair na rede, use `verificar(nav, consultar_saida=False, pais="BR")`. A tabela de países fica em
`coerencia.PAISES`.

## Estilo: medido

`testes/t_identidades.py` roda o mesmo roteiro (8 cliques e 2 textos, 62 teclas) em 4 sessões para cada estilo. A
**separação** é a diferença entre as médias de A e B dividida pelo desvio entre sessões da mesma identidade; acima
de ~2, um coletor consegue distinguir as duas.

| Métrica | A | B | Padrão | Separação A × B |
|---|---|---|---|---|
| Tecla apertada (ms) | 72,0 ± 1,2 | 112,8 ± 4,2 | 87,1 ± 4,5 | **15,0** |
| Entre teclas (ms) | 182,9 ± 11,7 | 152,4 ± 6,5 | 186,2 ± 2,1 | **3,4** |
| Botão apertado (ms) | 90,8 ± 11,1 | 72,3 ± 7,4 | 103,8 ± 3,9 | 2,0 |
| Viagem do mouse (ms) | 440 ± 31 | 392 ± 30 | 388 ± 12 | 1,6 |
| Pausa antes do clique (ms) | 115,9 ± 13,7 | 102,9 ± 8,8 | 125,5 ± 15,9 | 1,2 |
| Ponto do clique (fração da largura) | 0,51 ± 0,07 | 0,43 ± 0,07 | 0,52 ± 0,08 | 1,0 |

O que a tabela mostra:

- **Teclado**: cada identidade tem um ritmo próprio e constante, bem distinto do das outras.
- **Mouse**: a diferença existe, mas com 8 cliques por sessão ela some no ruído de cada ação.
- **Padrão**: todas as sessões saem com praticamente o mesmo ritmo (desvio de 2 ms entre teclas). Sem
  identidades, todas as sessões parecem **a mesma pessoa média**.

## Comparação com o que já existia

Mesmo PC e mesma rede, Chrome/Edge 158.

| Teste | Antes (Chrome, padrão) | Chrome, estilo A | Chrome, estilo B | Chrome, fuso NY | Edge |
|---|---|---|---|---|---|
| 5 sites de detecção | sem alerta | sem alerta | — | sem alerta | sem alerta |
| fingerprint-scan: nota | 25 / 5 / 20 | 5 / 5 / 20 | 5 / 20 / 25 | 20 / 20 / 20 | 25 / 20 / 20 |
| … Behaviour | 10 / 5 / 5 | 5 / 5 / 5 | 5 / 5 / 10 | 5 / 5 / 5 | 10 / 5 / 5 |
| … Browser | 0 | 0 | 0 | **15 / 15 / 15** | 0 |
| … Network | 15 / 0 / 15 | 0 / 0 / 15 | 0 / 15 / 15 | 0 / 0 / 0 | 15 / 15 / 15 |

- **Nenhuma piora** nos detectores com estilo, Edge ou fuso emulado.
- **Nenhuma melhora mensurável** na nota de uma sessão isolada. Era o esperado: esses sites julgam uma visita por
  vez, e o ganho das identidades aparece quando um antibot **cruza sessões** (ver se o mesmo "jeito" e o mesmo
  ambiente voltam, ou se muitas contas têm o mesmo jeito).
- **Network** oscila nas linhas todas, inclusive antes: é `liveProxyActivity` do lado do servidor, causado pela
  latência de ~450 ms desta rede, não pelo motor.
- **Fuso incoerente com o IP custa caro** (+15 constante). Use `coerencia.verificar`.

## Edge

- Passa nos 5 detectores e se apresenta como "Microsoft Edge 158", sem falsificação.
- Leva ~7 s para abrir, contra ~2,5 s do Chrome.
- **Cuidado medido:** sem flags, em 3 de 3 perfis novos o Edge entrou sozinho na conta do Windows (conta
  corporativa) e abriu `edge://sync-confirmation-dialog`. O perfil automatizado ficaria ligado à conta de trabalho.
  O motor agora passa `--disable-sync --disable-features=msImplicitSignin,msEdgeSyncConsent` sempre que o
  executável é o Edge; com elas, 0 contas e nenhum diálogo (3 de 3). Um perfil de Edge criado antes disso pode já
  estar com a conta: crie a identidade de novo.
