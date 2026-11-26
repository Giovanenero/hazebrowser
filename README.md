# hazebrowser

Webdriver próprio sobre o **Chrome já instalado na máquina**, falando o protocolo de depuração do Chrome
(CDP — Chrome DevTools Protocol) direto por websocket. Sem Playwright, sem Selenium, sem Chromium modificado.
Clica e digita com os tempos e as trajetórias de uma pessoa. O objetivo é que, para o site, a sessão pareça um
Chrome comum usado por alguém.

Dependência única fora da biblioteca padrão do Python: `websocket-client`.

```python
from hazebrowser import Navegador

with Navegador() as nav:
    aba = nav.aba
    aba.ir("https://exemplo.com/busca")
    aba.digitar("#documento", "12345678900")   # campo com máscara funciona (são teclas reais)
    aba.teclado.tecla("Tab")                   # Tab/Enter rende menos suspeita que clicar em tudo
    aba.selecionar("#tipo", texto="Opção A")
    aba.clicar("button[type=submit]")
    aba.esperar("#resultado")
    print(aba.texto("#resultado"))
```

## Por que existe

Navegadores de automação prontos (Playwright, Selenium) são reconhecidos pelos detectores de robô. Alternativas
que passam (Patchright, CloakBrowser, Camoufox) têm custo: Chromium modificado, perfil próprio, dependências
pesadas. O `hazebrowser` fica no **Chrome oficial** e controla exatamente o que é enviado ao navegador, seguindo
um conjunto de regras — cada uma medida contra detectores reais (ver [docs/anti-deteccao.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/anti-deteccao.md)).

## Instalação

```bash
pip install hazebrowser
# opcional: desafio de áudio do reCAPTCHA
pip install "hazebrowser[audio]"
```

Para desenvolver a partir do código-fonte: `pip install -e .` na raiz do repositório.

Requisitos: Python 3.10+, Google Chrome ou Microsoft Edge instalado, Windows (o modo de entrada pelo sistema operacional e o layout
real de teclado usam a API do Windows; o modo CDP funciona em qualquer SO, com o layout caindo no americano fora
do Windows).

## Conceitos

```
Navegador  ── abre o chrome.exe com porta de depuração; um websocket para o navegador inteiro
  └─ Aba   ── uma página; sessão própria; tem Mouse, Teclado e a Saída de entrada
       └─ Quadro ── um frame (o principal ou um iframe), com mundo isolado próprio para JavaScript
```

- **Navegador**: abre e controla o Chrome. `with Navegador(...) as nav:` fecha tudo no fim.
- **Aba**: uma página. `nav.aba` é a primeira; `nav.nova_aba(url)` abre outra. Tem os atalhos de uso diário
  (`ir`, `clicar`, `digitar`, `selecionar`, `esperar`, `texto`...), além de `mouse` e `teclado`.
- **Quadro**: um frame. `aba.principal` é o frame de cima; `aba.quadro(url_contem=...)` acha um iframe (inclusive
  de outra origem, como reCAPTCHA ou Turnstile) e oferece os mesmos métodos.

Referência completa de classes e métodos: [docs/referencia-api.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/referencia-api.md).

## Digitação: humana ou rápida

```python
Navegador(digitacao="humana")   # padrão: ritmo de pessoa, ~0,2 s por caractere
Navegador(digitacao="rapida")   # as mesmas teclas de verdade, sem pausa
aba.digitar("#documento", valor, modo="rapida")   # troca só nesta chamada
```

A rápida economiza tempo; a máscara de campo continua funcionando (são teclas reais). Antibot que mede ritmo de
digitação pode notar a rápida. Ver [docs/entrada-mouse-teclado.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/entrada-mouse-teclado.md).

## Duas saídas de entrada

| `entrada=` | Como o evento entra | Paralelo | Observação |
|---|---|---|---|
| `"cdp"` (padrão) | `Input.*` do CDP (`isTrusted=true`) | **sim**, várias janelas | a janela pode ficar atrás de outras |
| `"sistema"` | `SendInput` do Windows: cursor e teclado reais | não, 1 por vez | janela na frente; ninguém pode usar o PC; o motor para se o Chrome perder o foco |

## Proxy com usuário e senha

```python
Navegador(proxy="host:porta:usuario:senha")      # ex.: "proxy.exemplo.com:8080:usuario:senha123"
Navegador(proxy="http://usuario:senha@host:porta")
```

O Chrome não aceita senha na flag de proxy; o motor sobe um repassador local em `127.0.0.1` que injeta a senha,
sem interceptar as requisições da página. Com proxy, o WebRTC fica restrito ao proxy (não vaza o IP real).
Ver [docs/proxy.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/proxy.md).

## Identidades (várias pessoas na mesma máquina)

```python
from hazebrowser import Identidade, Navegador, coerencia

ident = Identidade.carregar_ou_criar("cliente_07", proxy="env:PROXY_07", idioma="pt-BR", fuso="America/Sao_Paulo")
with Navegador(identidade=ident) as nav:
    coerencia.verificar(nav)          # o fuso e o idioma batem com o país do IP?
```

Cada identidade guarda o próprio perfil, proxy, idioma, fuso, janela, navegador (Chrome ou Edge) e o **jeito de
mexer e digitar**, sempre igual entre as sessões dela e diferente das outras. Nada do fingerprint é falsificado;
por isso o hardware (canvas, WebGL, fontes) continua o mesmo entre identidades da mesma máquina. Medições em
[docs/identidades.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/identidades.md).

## Chrome ou Edge

```python
Navegador(navegador="auto")   # padrão: Chrome; se não houver, Edge (vem em todo Windows)
Navegador(navegador="edge")
```

O Edge passa nos mesmos detectores. Sem flags ele entra sozinho na conta do Windows; o motor impede isso.

## Captchas

```python
from hazebrowser import turnstile, recaptcha

turnstile.passar(aba)                               # Cloudflare Turnstile: 1 clique, espera o token
recaptcha.clicar_caixinha(aba, transcrever=f)       # reCAPTCHA v2: caixinha e, se vier imagem, áudio
```

O reCAPTCHA v2 usa o caminho de **áudio** (acessibilidade) quando o Google exige imagens: clica no fone, baixa o
MP3 pelo próprio frame e chama `transcrever(mp3_bytes) -> texto`. O transcritor não faz parte da biblioteca
(nos testes é o faster-whisper local). Ver [docs/captchas.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/captchas.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/arquitetura.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/arquitetura.md) | como as peças se encaixam, a conexão, o ciclo de vida |
| [docs/referencia-api.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/referencia-api.md) | **todas as classes e métodos**, com assinatura e descrição |
| [docs/entrada-mouse-teclado.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/entrada-mouse-teclado.md) | planos humanos, modos de digitação, as duas saídas |
| [docs/anti-deteccao.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/anti-deteccao.md) | as regras do motor, cada uma medida |
| [docs/identidades.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/identidades.md) | identidades, estilo por pessoa, fuso, coerência IP × fuso, Edge |
| [docs/proxy.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/proxy.md) | o repassador local, formatos, WebRTC |
| [docs/captchas.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/captchas.md) | Turnstile e reCAPTCHA v2 (caixinha + áudio) |
| [docs/paralelo.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/paralelo.md) | várias sessões ao mesmo tempo, limites |
| [docs/headless-e-vm.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/headless-e-vm.md) | headless, Windows Sandbox, VM |
| [docs/desempenho.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/desempenho.md) | tempos medidos |
| [docs/defeitos-corrigidos.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/defeitos-corrigidos.md) | os bugs achados e como foram resolvidos |

## Testes

| Arquivo | O que faz |
|---|---|
| `testes/t_funcional.py` | página local: select, upload, máscara de campo, shadow DOM fechado, iframe, âncora |
| `testes/t_fingerprint_scan.py` | fingerprint-scan.com/behavior, nota 0–100 |
| `testes/t_bateria_sites.py` | deviceandbrowserinfo, Sannysoft, CreepJS, BrowserScan, BotD |
| `testes/t_headless_identidade.py` | o que muda entre janela e headless |
| `testes/t_recaptcha_audio.py` | demonstração do reCAPTCHA do Google: caixinha + áudio |
| `testes/t_identidades.py` | estilo por identidade (constante e distinguível) e coerência IP × fuso × idioma |
| `testes/laboratorio/` | comparação CDP × Windows evento a evento, métricas de comportamento |
| `testes/sandbox/` | rodar a bateria dentro do Windows Sandbox |

```bash
python testes/t_funcional.py        # precisa do Chrome instalado
```

## Exemplos

Em [exemplos/](https://github.com/Giovanenero/hazebrowser/tree/main/exemplos/): uso básico, várias sessões em paralelo e reCAPTCHA por áudio.

## Limitações conhecidas

- A rolagem pelo CDP não é animada (o CDP não tem o parâmetro; o modo sistema anima).
- Headless é detectável (ver [docs/headless-e-vm.md](https://github.com/Giovanenero/hazebrowser/blob/main/docs/headless-e-vm.md)); prefira janela visível.
- O layout real de teclado e o modo `sistema` dependem do Windows.

## Licença

MIT — ver [LICENSE](https://github.com/Giovanenero/hazebrowser/blob/main/LICENSE).

## Aviso legal

Esta biblioteca automatiza o próprio Chrome/Edge instalado na máquina, com clique e digitação reais; ela não
contorna autenticação, não resolve captcha com serviço de terceiros e não explora vulnerabilidade de software. O
uso é de responsabilidade de quem a executa: respeite os termos de uso de cada site e a legislação aplicável.
