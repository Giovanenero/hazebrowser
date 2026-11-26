# Changelog

## Não lançado

### Adicionado

- `Identidade` (`identidade.py`): perfil, proxy (`"env:VAR"`), idioma, fuso, janela, navegador e estilo
  guardados por identidade. `Navegador(identidade=...)`. Ver [docs/identidades.md](docs/identidades.md).
- `humano.Estilo`: o jeito de mexer e digitar vira parâmetro. `Estilo.sortear(semente)` dá o jeito de uma
  pessoa; `humano.RAPIDO` é a ponta rápida da mesma faixa (ver [docs/desempenho.md](docs/desempenho.md));
  `humano.PADRAO` mantém o comportamento anterior.
- `Navegador(navegador="auto"|"chrome"|"edge")`: suporte ao Edge, usado quando não há Chrome.
- `Navegador(fuso=...)`: fuso por `Emulation.setTimezoneOverride` em páginas e iframes.
- `Navegador(saida=...)` / `proxy_local.SaidaLocal`: prende só o navegador a outra interface de rede, sem
  mudar a rota do resto da máquina.
- `coerencia.verificar`: compara fuso e idioma com o país do IP de saída.
- Testes: `t_identidades.py`; `t_bateria_sites.py` e `t_fingerprint_scan.py` aceitam `--navegador`, `--fuso`,
  `--idioma`, `--semente`.
- Licença MIT (`LICENSE`) e metadados de publicação no `pyproject.toml`.

### Corrigido

- `t_funcional.py`: o teste do `<select>` esperava um valor que a página não tem mais.

### Desempenho

- `_estavel()` e os intervalos de polling internos (`esperar`, `esperar_carga`, `Aba.quadro`) encolhidos —
  burocracia de CDP invisível ao site, sem efeito na qualidade da detecção. Detalhes e medições em
  [docs/desempenho.md](docs/desempenho.md).

## 0.1.0 — 2026-11-26

Primeira versão como repositório próprio (extraída do protótipo `MOTOR_CDP`).

- Controle do Chrome instalado por CDP direto, sem `Runtime.enable`, com JavaScript em mundo isolado.
- Mouse e teclado humanos (`humano.py`), por duas saídas: `cdp` (paralelo) e `sistema` (SendInput do Windows).
- Layout real do teclado do Windows (ABNT2 etc.), com teclas mortas para acentos.
- Dois modos de digitação: `humana` (padrão) e `rapida`.
- Iframes de outra origem acessíveis (auto-attach) e shadow DOM fechado alcançável (pierce).
- Proxy com usuário e senha via repassador local (`proxy_local.py`); WebRTC restrito ao proxy.
- Turnstile (Cloudflare) e reCAPTCHA v2 (caixinha + desafio de áudio com transcritor plugável).
- Correções que moldaram o motor em [docs/defeitos-corrigidos.md](docs/defeitos-corrigidos.md).
