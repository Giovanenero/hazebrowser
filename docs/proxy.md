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
Navegador(proxy="host:porta:usuario:senha")        # ex.: "proxy.exemplo.com:8080:usuario:senha123"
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

## Saída por outra interface de rede

Para prender só o navegador a uma interface específica (por exemplo, um modem 4G USB), sem mudar a rota do
resto da máquina:

```python
Navegador(saida="modem")           # interface cujo gateway é 192.168.100.1 (ou HAZE_MODEM_GATEWAY)
Navegador(saida="via:192.168.8.1") # qualquer outro gateway
Navegador(saida="10.0.0.5")        # IP local da interface, direto
```

Não combina com `proxy=`. Funciona como o repassador de proxy, mas sem proxy de cima: cada conexão do
navegador é aberta presa a esse IP local (`socket.create_connection(..., source_address=(ip, 0))`); o Windows
roteia pela interface dona desse IP. Ver `proxy_local.SaidaLocal`.

## Rede corporativa (WPAD)

Se a rede anuncia um proxy por WPAD que pede login de domínio (comum em VM/Sandbox sem domínio), o Chrome pode
falhar com `ERR_INVALID_AUTH_CREDENTIALS`. Defina `HAZE_SEM_PROXY=1` para o Chrome sair direto, ignorando o
proxy anunciado.
