# Proxy com usuário e senha

O Chrome não aceita `usuario:senha` na flag `--proxy-server`. A saída usual (interceptar com `Fetch.enable` e
responder o pedido de autenticação pelo CDP) pausa **toda** requisição da página — mais lento e mais coisa para
dar errado em iframe/worker. O motor faz diferente: sobe um **repassador local** (`proxy_local.py`).

```
Chrome ──> 127.0.0.1:<porta livre> (repassador, sem senha) ──> proxy de cima (com Proxy-Authorization) ──> site
```

- **HTTPS** (`CONNECT host:443`): o repassador pede o túnel ao proxy de cima já com a senha e, aceito, só copia
  bytes. O TLS é do próprio Chrome, ponta a ponta; o repassador **não vê o conteúdo**.
- **HTTP comum**: injeta o cabeçalho `Proxy-Authorization` no pedido e fecha a conexão no fim (sem reaproveitar),
  para cada pedido sair com a senha.
- Escuta **só** em `127.0.0.1`. A senha fica em memória e **nunca** vai para log.

## Uso

```python
Navegador(proxy="host:porta:usuario:senha")        # formato dos PROXY_xx de um .env
Navegador(proxy="http://usuario:senha@host:porta")
Navegador(proxy="http://host:porta")               # sem senha: vai direto na flag do Chrome
Navegador(proxy="socks5://host:porta")
```

Formatos aceitos por `proxy_local.separar`:

- `host:porta:usuario:senha` (quatro campos separados por `:`)
- URL: `esquema://[usuario:senha@]host:porta`

## WebRTC

Com proxy, o motor adiciona `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`. Sem isso, o WebRTC
(STUN por UDP) mostraria o IP **real** ao lado do IP do proxy — e IP divergente é um sinal clássico de proxy em
antibot.

## Rede corporativa (WPAD)

Se a rede anuncia um proxy por WPAD que pede login de domínio (comum em VM/Sandbox sem domínio), o Chrome pode
falhar com `ERR_INVALID_AUTH_CREDENTIALS`. Defina `HAZE_SEM_PROXY=1` para o Chrome sair direto, ignorando o
proxy anunciado.
