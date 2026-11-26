# Defeitos achados e corrigidos

Histórico dos bugs que moldaram o motor. Útil para não reintroduzi-los.

| Defeito | Efeito | Correção |
|---|---|---|
| Porta de depuração 0 (`--remote-debugging-port=0`) | o Chrome 157 ligava `navigator.webdriver=true` | porta livre **sorteada** e passada ao Chrome |
| Callbacks de evento rodando na thread de leitura | página com iframe de outra origem (Cloudflare, reCAPTCHA) travava 30 s — um callback esperava resposta que só a thread bloqueada leria | **thread própria** de despacho de eventos (fila) |
| `quadros()` sem os iframes de outro processo | `aba.quadro("bframe")` nunca achava o desafio do reCAPTCHA num site de terceiro (na demo do próprio Google, mesmo processo, achava) | iframes de outro processo entram pelo **auto-attach**, pendurados no frame pai |
| Desafio do reCAPTCHA escolhido sem olhar a visibilidade | com dois reCAPTCHAs na página, pegava o do **invisível** (escondido): o clique no fone não fazia nada | `_bframe` usa `visivel=True` |
| Aceite do áudio só pela "caixinha marcada" | site que fecha o aviso e refaz a busca assim que o Google aceita fazia o aceite parecer recusa | aceite = marcada **ou** desafio fechado sem mensagem de erro |
| `<select>` com setas perdidas em paralelo | com 5 janelas, 2 de 100 seleções paravam antes (setas perdidas enquanto a lista abria) | `selecionar` **confere e corrige** até 2 vezes |

Como foram achados: a porta 0 saiu de uma bissecção das flags do Chrome (`testes/t_bisseccao_webdriver*.py`);
o travamento de 30 s e a visibilidade do reCAPTCHA saíram de testes com Cloudflare e reCAPTCHA reais.
