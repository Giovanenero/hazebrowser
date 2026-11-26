# Changelog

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
