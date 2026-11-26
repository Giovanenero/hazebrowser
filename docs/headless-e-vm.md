# Headless, VM e Sandbox

| Ambiente | Resultado medido |
|---|---|
| Janela normal no PC | fingerprint-scan/behavior 0–5; 5 sites de detecção sem alerta |
| Headless (`--headless=new`) | **detectado** nos 5 sites de detecção; num registro com reCAPTCHA, desafio em ~85% das consultas e ~3,5× mais lento |
| Windows Sandbox | sem headless; precisa de `HAZE_SEM_PROXY` e das flags de GPU; fingerprint-scan 17 (host 5); sobram sinais da VM (tamanho de tela, memória, latência do mouse) |

## Headless

Funciona (`Navegador(headless=True)`) e faz as consultas, mas o reCAPTCHA e os detectores **percebem** o
headless: mais desafio e mais lentidão. Se a meta é só não ter janela atrapalhando quem usa o PC, o caminho
melhor é **janela visível posicionada fora da área do monitor** (`posicao=(x, y)` com coordenadas fora da tela):
some da vista mas o Chrome continua "com tela de verdade" para o site.

`entrada="sistema"` é incompatível com headless (não há cursor nem janela para o `SendInput` agir).

## Windows Sandbox / VM

O Chrome com janela normal roda dentro do Windows Sandbox, mas:

- a rede corporativa anuncia proxy por WPAD → defina `HAZE_SEM_PROXY=1`;
- a vGPU pode travar o Chrome → `HAZE_ARGS_EXTRA="--force_low_power_gpu --disable-gpu-compositing"` (de ~0,1 fps
  para ~46 fps);
- sobram sinais de VM (tamanho de tela, memória, latência do mouse) que pioram a nota.

Hyper-V não foi testado (exige administrador). Em `testes/sandbox/` há os scripts para rodar a bateria dentro do
Sandbox.

**Recomendação atual:** janela visível no PC real. Se o problema é não atrapalhar quem usa o PC, prefira janela
fora da área da tela a headless.
