# Captchas

O motor não forja token nem usa serviço externo de captcha. Ele interage com o widget como uma pessoa: um clique
real (mouse do motor, `isTrusted=true`) e, no reCAPTCHA, o caminho de **áudio** (acessibilidade) quando o Google
exige imagens.

## Turnstile (Cloudflare) — `turnstile.passar(aba)`

```python
from hazebrowser import turnstile
if turnstile.passar(aba):          # espera o token; se não vier, clica no checkbox e espera de novo
    ...                             # seguir o fluxo
```

Muitos Turnstile validam sozinhos (passivos), então o motor tenta ler o token **antes** de clicar. Para o
clique, basta a posição do **widget** na página (`div.cf-turnstile` / `[data-sitekey]`): o checkbox renderiza no
canto esquerdo-centro dele, sem precisar entrar no iframe do Cloudflare. Medido num portal público protegido por
Turnstile: validou sozinho em 6 de 6, sem clique.

## reCAPTCHA v2 — `recaptcha.clicar_caixinha(aba, transcrever=f)`

```python
from hazebrowser import recaptcha

def transcrever(mp3: bytes) -> str:
    ...          # seu motor de fala-para-texto; nos testes, faster-whisper local

r = recaptcha.clicar_caixinha(aba, transcrever=transcrever)
# r in {"ok", "ok_audio", "imagens", "audio_bloqueado", "audio_falhou", "sem_caixinha", "sem_veredito"}
```

Passo a passo:

1. Espera a **caixinha visível** (o iframe `anchor` com `size=normal`; o selo do reCAPTCHA invisível é ignorado).
2. Um clique real na caixinha.
3. Veredito: caixinha marcada → `ok`. Desafio de imagens → se houver `transcrever`, segue para o áudio.
4. **Áudio**: no desafio **visível** (uma página pode ter dois reCAPTCHAs, cada um com o seu desafio), clica no
   ícone do fone, baixa o MP3 pelo próprio frame do Google (cookies da sessão), passa para
   `transcrever(mp3) -> texto` e digita a resposta. Se errar, pede outro áudio (até 3).
5. **Aceite**: caixinha marcada **ou** desafio fechado sem mensagem de erro (há site que fecha o aviso e segue
   assim que o Google aceita).

### O transcritor

Não faz parte da biblioteca: é uma função sua `bytes_do_mp3 -> texto`. O desafio de áudio fala números/palavras
em inglês; um modelo pequeno basta. Exemplo com faster-whisper local (ver `testes/t_recaptcha_audio.py`):

```python
from faster_whisper import WhisperModel
modelo = WhisperModel("small", device="cpu", compute_type="int8")

def transcrever(mp3: bytes) -> str:
    open("a.mp3", "wb").write(mp3)
    segs, _ = modelo.transcribe("a.mp3", language="en")
    return " ".join(s.text for s in segs).strip()
```

### Resultados medidos

- Página de demonstração do Google: 5 de 5 resolvidos pelo áudio na 1ª tentativa; formulário aceito pelo servidor
  do Google.
- Página de teste em outro domínio (github.io): token gerado (prova de que o motor acha o iframe de outra origem).

> O desafio de áudio é a rota de **acessibilidade** do próprio reCAPTCHA. Respeite os termos do site e os limites
> de uso; o Google recusa o áudio ("consultas automáticas") quando o IP está com reputação ruim por excesso de
> requisições — a resposta `audio_bloqueado` indica isso.
