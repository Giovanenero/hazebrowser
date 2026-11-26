# Referência de API

Todas as classes e métodos públicos. Importação principal:

```python
from hazebrowser import Navegador, Aba, Quadro, Mouse, Teclado, Layout, ErroCDP, Tempo
from hazebrowser import Identidade, Estilo, coerencia, achar_executavel
from hazebrowser import recaptcha, turnstile, proxy_local
```

Convenções: todo `seletor` é um seletor CSS; a busca atravessa shadow DOM aberto e, se não achar, shadow DOM
fechado. Coordenadas de clique são em pixels da janela. Tempos (`timeout`) são em segundos.

---

## `Navegador`

Abre o Chrome (ou o Edge) instalado com porta de depuração e o controla por CDP.

```python
Navegador(perfil=None, headless=False, janela=None, proxy=None, exe=None,
          args=None, page_enable=True, idioma=None, entrada="cdp", posicao=None,
          foco_emulado=None, digitacao="humana", navegador=None, fuso=None,
          estilo=None, identidade=None, saida=None)
```

| Parâmetro | Significado |
|---|---|
| `perfil` | pasta de perfil persistente; `None` = temporária, apagada ao fechar |
| `headless` | `True` abre sem janela (**detectável**; ver docs/headless-e-vm.md). Incompatível com `entrada="sistema"` |
| `janela` | `(largura, altura)` da janela real (não é emulação); `None` = `(1280, 900)` |
| `proxy` | `"host:porta:usuario:senha"`, `"http://usuario:senha@host:porta"`, `"http://host:porta"` ou `"socks5://host:porta"` |
| `saida` | prende só o navegador a outra interface de rede: `"modem"`, `"via:<gateway>"` ou um IP local. Não combina com `proxy`. Ver [proxy.md](proxy.md) |
| `exe` | caminho do executável; tem prioridade sobre `navegador` |
| `navegador` | `"auto"` (padrão: Chrome; se não houver, Edge), `"chrome"` ou `"edge"` |
| `args` | lista de flags extras do navegador |
| `page_enable` | liga o domínio `Page` (eventos de carga/diálogo). Medido sem efeito no detector |
| `idioma` | idioma do navegador inteiro (`--lang`) |
| `fuso` | fuso IANA (`"America/New_York"`) por `Emulation.setTimezoneOverride` em cada página e iframe; `None` = o do Windows, nada emulado. Ver [identidades.md](identidades.md) |
| `entrada` | `"cdp"` (padrão, paralelo) ou `"sistema"` (mouse/teclado reais do Windows) |
| `posicao` | `(x, y)` da janela na tela (espalhar várias) |
| `foco_emulado` | `None` = emulado no modo CDP, real no modo sistema |
| `digitacao` | `"humana"` (padrão) ou `"rapida"` |
| `estilo` | `Estilo` (jeito de mexer e digitar); `None` = `humano.PADRAO` |
| `identidade` | `Identidade`: preenche perfil, proxy, idioma, fuso, janela, posição, navegador e estilo. Argumento passado explicitamente vale mais |

Atributos e métodos:

| Membro | Descrição |
|---|---|
| `nav.aba` | a primeira `Aba` (criada ao abrir) |
| `nav.nova_aba(url="about:blank") -> Aba` | abre outra aba (e navega, se `url` ≠ about:blank) |
| `nav.cookies(dominio_contem="") -> list[dict]` | cookies do navegador, filtrados por domínio |
| `nav.user_agent() -> str` | o user-agent real do Chrome |
| `nav.digitacao` | modo de digitação atual (dá para trocar: `nav.digitacao = "rapida"`) |
| `nav.estilo` | o `Estilo` em uso (dá para trocar entre ações) |
| `nav.eh_edge` | `True` se o executável é o Edge |
| `nav.identidade` | a `Identidade` usada, ou `None` |
| `nav.fechar()` | fecha o Chrome, o websocket, o repassador de proxy e o perfil temporário |
| `with Navegador() as nav:` | fecha tudo automaticamente ao sair |

---

## `Aba`

Uma página. Tem `aba.mouse`, `aba.teclado` e atalhos para o frame principal.

### Navegação

| Método | Descrição |
|---|---|
| `aba.ir(url, timeout=60, esperar="complete")` | navega e espera a carga. `esperar="interactive"` volta antes de `complete` (útil com Cloudflare) |
| `aba.esperar_carga(timeout=60, estado="complete")` | espera a página carregar sem navegar |
| `aba.esperar_responder(timeout=120, folga=2.0)` | espera a página **destravar** (sites que travam o processo com cálculos por ~1 min) |
| `aba.url` | a URL atual (do frame principal) |
| `aba.trazer_para_frente()` | põe a janela na frente (`Page.bringToFront`; no modo sistema, foca pelo Windows) |

### Ações no frame principal (atalhos)

Estes repassam para `aba.principal` (um `Quadro`):

| Método | Descrição |
|---|---|
| `aba.clicar(seletor, indice=0, timeout=15, esperar_livre=3)` | espera, confere que está livre e clica com o mouse humano |
| `aba.digitar(seletor, texto, limpar=True, timeout=15, conferir=True, modo=None)` | clica e digita tecla por tecla |
| `aba.selecionar(seletor, texto=None, valor=None, timeout=15)` | escolhe opção de `<select>` pelo teclado |
| `aba.enviar_arquivo(seletor, caminhos)` | coloca arquivo(s) num `<input type=file>` sem abrir a janela do Windows |
| `aba.esperar(seletor, timeout=15, visivel=True) -> dict` | espera o elemento aparecer; devolve a caixa |
| `aba.esperar_js(expressao, timeout=15, intervalo=0.25)` | espera uma expressão JS virar verdadeira |
| `aba.texto(seletor) -> str` | `innerText`/`textContent` do elemento |
| `aba.valor(seletor) -> str` | `value` do elemento |
| `aba.existe(seletor) -> bool` | o elemento existe? |
| `aba.js(expressao, *args, timeout=30)` | avalia JS no **mundo isolado** do frame principal |

### Frames

| Método | Descrição |
|---|---|
| `aba.principal -> Quadro` | o frame de cima |
| `aba.quadros() -> list[Quadro]` | todos os frames (inclusive iframes de outra origem) |
| `aba.quadro(url_contem="", nome="", visivel=None, timeout=15) -> Quadro` | o primeiro frame que bate; `visivel=True` exige o iframe na tela |
| `aba.iframe_visivel(quadro) -> bool` | o iframe está visível na tela? |

### Diálogos, captura, JS da página

| Método | Descrição |
|---|---|
| `aba.captura(caminho=None) -> bytes` | screenshot PNG (grava em `caminho`, se dado) |
| `aba.responder_dialogo(aceitar=True, texto="")` | responde a um `alert/confirm/prompt` |
| `aba.dialogos` | lista de diálogos que apareceram |
| `aba.js_pagina(expressao)` | avalia no **mundo da página** (lê globais como `window.__NEXT_DATA__`). **Exceção** à regra do mundo isolado: um getter armadilhado pode notar; use só depois da parte sensível |
| `aba.fechar()` | fecha a aba |

---

## `Quadro`

Um frame. Os atalhos de `Aba` apontam para o `Quadro` principal; para um iframe, pegue-o com `aba.quadro(...)` e
chame os mesmos métodos.

### Localizar e ler

| Método | Descrição |
|---|---|
| `q.elemento(seletor, indice=0) -> str \| None` | `objectId` do elemento no mundo isolado, ou `None` |
| `q.caixa(seletor, indice=0, rolar=True) -> dict \| None` | posição (em coords da janela) e estado: `x, y, w, h, visivel, habilitado, coberto, tag, texto` |
| `q.existe(seletor) -> bool` | — |
| `q.contar(seletor) -> int` | quantos elementos batem (atravessa shadow DOM) |
| `q.texto(seletor)` / `q.valor(seletor)` / `q.atributo(seletor, nome)` | leitura |
| `q.html() -> str` | `outerHTML` do documento do frame |

### Esperar

| Método | Descrição |
|---|---|
| `q.esperar(seletor, timeout=15, visivel=True) -> dict` | espera aparecer; `Tempo` se estourar |
| `q.esperar_js(expressao, timeout=15, intervalo=0.25)` | espera a expressão JS virar verdadeira |

### Agir

| Método | Descrição |
|---|---|
| `q.clicar(seletor, indice=0, timeout=15, esperar_livre=3) -> dict` | espera aparecer, parar de se mexer e ficar livre (nada por cima, como aviso de cookie); clica com o mouse humano |
| `q.digitar(seletor, texto, limpar=True, timeout=15, conferir=True, modo=None)` | clica no campo, apaga com Ctrl+A/Backspace e digita tecla por tecla (funciona com máscara de campo). `conferir` apenas avisa no log se o valor final diverge |
| `q.selecionar(seletor, texto=None, valor=None, timeout=15)` | abre o `<select>`, anda com as setas e confirma com Enter; confere e corrige até 2 vezes |
| `q.enviar_arquivo(seletor, caminhos)` | `caminhos`: um `str` ou lista de `str` |

### JavaScript e download

| Método | Descrição |
|---|---|
| `q.js(expressao, *args, timeout=30)` | avalia no mundo isolado. Com `args`, `expressao` é uma função: `"(a, b) => ..."`. Devolve o valor (JSON) |
| `q.baixar(url) -> bytes` | baixa pelo próprio frame (mesma origem, cookies e TLS do navegador) |
| `q.liberar()` | solta os objetos capturados no mundo isolado (chamado sozinho a cada clique) |

---

## `Mouse` (`aba.mouse`)

Comportamento humano; os pontos e tempos vêm de `humano.py`.

| Método | Descrição |
|---|---|
| `mouse.mover(x, y, largura_alvo=40, botoes=0, sem_pressa=False)` | leva o ponteiro até `(x, y)` com trajetória humana |
| `mouse.clicar(x, y, largura_alvo=40, botao="left", duplo=False)` | move, pausa e clica |
| `mouse.rolar(dy, x=None, y=None)` | roda do mouse em "dentes", com ritmo de dedo |
| `mouse.arrastar(x0, y0, x1, y1)` | pressiona, arrasta e solta |
| `mouse.passear(n=3, area=None)` | movimentos a toa (dá "história" ao ponteiro antes da 1ª ação) |

## `Teclado` (`aba.teclado`)

| Método | Descrição |
|---|---|
| `teclado.digitar(texto, ritmo=1.0, modo=None)` | digita o texto. `modo="humana"` (ritmo de pessoa) ou `"rapida"` (sem pausa). Caractere fora do layout entra por inserção direta (fica no log) |
| `teclado.tecla(nome, mods=0)` | uma tecla de controle: `Enter`, `Tab`, `Backspace`, `Escape`, `Delete`, `Home`, `End`, `ArrowUp/Down/Left/Right`, `PageUp/Down` |
| `teclado.atalho(modificador, letra)` | `Ctrl+A`, `Ctrl+C`... `modificador`: `"Control"` ou `"Alt"` |

## `Layout` (`nav.layout`)

Mapa do teclado real do Windows (ABNT2 etc.), lido via `ToUnicodeEx`. Fora do Windows cai no americano.

| Método | Descrição |
|---|---|
| `layout.golpes(ch) -> list[Golpe] \| None` | teclas para produzir `ch` (acento = tecla morta + letra); `None` se o layout não produz |
| `layout.especial(nome) -> Golpe` | o `Golpe` de uma tecla de controle |
| `layout.code_de(ch) -> str` | o `KeyboardEvent.code` da tecla de `ch` |

### `Golpe`

Dataclass de um aperto de tecla: `code`, `vk`, `key`, `texto`, `shift`, `altgr`, `morta`, `key_solta`.

---

## Captchas

### `turnstile` (Cloudflare)

| Função | Descrição |
|---|---|
| `turnstile.passar(aba, timeout=40, tentativas_clique=3) -> bool` | espera o token; se não vier sozinho, clica no checkbox e espera. `True` se validou |
| `turnstile.token_presente(aba) -> bool` | já há token? |
| `turnstile.ler_token(aba) -> str` | o valor do token |

### `recaptcha` (reCAPTCHA v2)

| Função | Descrição |
|---|---|
| `recaptcha.clicar_caixinha(aba, timeout=20, transcrever=None, log=None) -> str` | espera a caixinha, clica e lê o veredito; se vier desafio de imagens e houver `transcrever`, resolve por áudio |
| `recaptcha.resolver_audio(aba, transcrever, tentativas=3, log=None) -> str` | troca para o desafio de áudio, baixa o MP3, chama `transcrever(bytes) -> str` e responde |
| `recaptcha.marcada(aba) -> bool` | a caixinha está marcada? |
| `recaptcha.pediu_imagens(aba) -> bool` | apareceu o desafio de imagens? |
| `recaptcha.caixa(aba) -> dict \| None` | posição da caixinha na página |

Resultados de `clicar_caixinha`: `ok`, `ok_audio`, `imagens` (sem transcritor), `audio_bloqueado`
(Google recusou: "consultas automáticas"), `audio_falhou`, `sem_caixinha`, `sem_veredito`.

`transcrever` é uma função sua `bytes_do_mp3 -> texto`. Ver [captchas.md](captchas.md).

---

## Proxy

### `proxy_local`

| Função/Classe | Descrição |
|---|---|
| `proxy_local.separar(proxy) -> (host, porta, usuario, senha)` | entende os dois formatos de proxy |
| `proxy_local.Repassador(host, porta, usuario, senha)` | sobe o repassador local; `.endereco` = `http://127.0.0.1:<porta>`; `.fechar()` encerra |

Normalmente você não usa isto direto: passe `proxy=` ao `Navegador` e ele cuida do repassador.

---

## Identidades

Visão geral e medições em [identidades.md](identidades.md).

### `Identidade`

```python
Identidade(nome, raiz=raiz_padrao(), navegador="auto", proxy=None, idioma=None, fuso=None,
           janela=None, posicao=None, semente=0, criada_em="")
```

| Membro | Descrição |
|---|---|
| `Identidade.carregar_ou_criar(nome, raiz=None, **campos)` | carrega; se não existir, cria (sorteia `semente` e `janela`) e salva. Campos passados que mudaram são atualizados; `semente` e `janela` nunca mudam por aqui |
| `Identidade.criar(nome, raiz=None, **campos)` | cria e salva (erro se já existir) |
| `Identidade.carregar(nome, raiz=None)` | lê `<raiz>/<nome>/identidade.json` |
| `Identidade.listar(raiz=None) -> list[str]` | nomes das identidades salvas |
| `ident.salvar()` | grava o JSON |
| `ident.estilo` | `Estilo.sortear(semente)` |
| `ident.pasta_perfil` | `<raiz>/<nome>/perfil` (perfil persistente do navegador) |
| `ident.proxy_resolvido()` | o proxy real; `"env:PROXY_07"` vira o valor da variável de ambiente |

`raiz` padrão: variável `HAZE_IDENTIDADES` ou `~/.hazebrowser/identidades`. Prefira `proxy="env:VARIAVEL"`
para a senha não ficar no JSON.

### `Estilo` (`humano.Estilo`)

| Membro | Descrição |
|---|---|
| `humano.PADRAO` (`hazebrowser.PADRAO`) | uma pessoa qualquer: faixas largas, igual ao comportamento anterior às identidades |
| `humano.RAPIDO` (`hazebrowser.RAPIDO`) | a ponta rápida da mesma faixa de `sortear()` (nunca além dela): uma pessoa ágil e decidida, não um atalho. ~20% mais rápido no clique, ~37% na digitação humana; sem diferença de nota nos detectores medidos (ver [desempenho.md](desempenho.md)) |
| `Estilo.sortear(semente)` | o jeito de uma pessoa: valores próprios dentro das faixas do padrão, determinístico pela semente |
| `Estilo.rapido()` | gera `RAPIDO` (fixo, sem semente) |
| `estilo.resumo() -> dict` | todos os parâmetros |

### `coerencia`

| Função | Descrição |
|---|---|
| `coerencia.verificar(nav, consultar_saida=True, pais=None) -> dict` | compara fuso e idioma com o país do IP de saída. `{"ok", "problemas", "avisos", "pais", "saida", "ambiente"}` |
| `coerencia.saida(nav) -> dict` | IP e país de saída (abre `cloudflare.com/cdn-cgi/trace` numa aba nova, pelo mesmo proxy) |
| `coerencia.ambiente(aba) -> dict` | fuso, deslocamento e idiomas que a página vê |
| `coerencia.PAISES` | tabela país → idiomas e fusos esperados (amplie conforme precisar) |

### `achar_executavel(navegador="auto") -> str | None`

Caminho do Chrome/Edge instalado (`"auto"`: Chrome e, se não houver, Edge).

---

## Exceções

| Exceção | Quando |
|---|---|
| `ErroCDP` | erro do protocolo (comando recusado, JS com exceção, elemento coberto/desabilitado) |
| `Tempo` | esgotou o tempo esperando algo (`esperar`, `esperar_js`, navegação, carga) — subclasse de `Exception`, irmã de `ErroCDP` |
