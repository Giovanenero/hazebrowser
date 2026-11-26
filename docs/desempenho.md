# Desempenho medido

| Cenário | Resultado |
|---|---|
| Portal com Cloudflare Turnstile real, digitação humana | ~26 s por consulta |
| Portal com Cloudflare Turnstile real, digitação rápida | ~11,5 s por consulta |
| Registro público com reCAPTCHA, 1 janela, IP direto | 13–15 s por consulta abrindo página nova; ~5 s reaproveitando a janela |
| Registro público com reCAPTCHA, 5 janelas, 5 proxies | 18,6 a 29,7 consultas por minuto, 100% de resposta |

Onde o tempo vai:

- **Página nova a cada consulta** custa caro (carregar o SPA, handshake do reCAPTCHA). Reaproveitar a mesma aba
  e só refazer a busca é muito mais rápido.
- **Digitação humana** acrescenta alguns segundos; a rápida elimina quase toda essa diferença.
- **Proxy estrangeiro** adiciona latência de ida e volta (ao site e ao Google do reCAPTCHA).
- O **reCAPTCHA por áudio**, quando aparece, acrescenta o tempo de baixar e transcrever o MP3.

Para volume, o gargalo real é a cota por IP do site, não o motor (ver [paralelo.md](paralelo.md)).
