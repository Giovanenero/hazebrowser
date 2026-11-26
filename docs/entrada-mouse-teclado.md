# Entrada: mouse e teclado

O motor separa **planejar** (onde e quando) de **executar** (por onde o evento sai). Os planos humanos ficam em
`humano.py`; quem os executa é uma das duas saídas.

## Planos humanos (`humano.py`)

**Mouse.** Trajetória feita de submovimentos: curva de Bézier com perfil de velocidade assimétrico (acelera
rápido, freia devagar, como a mão — o jerk mínimo puro é simétrico demais), tremor suave (passa-baixa, não ruído
branco), e correção perto do alvo proporcional ao tamanho do alvo. A duração segue a **lei de Fitts** (mais longe
e alvo menor = mais tempo) com variação individual. Em movimentos longos, às vezes ultrapassa o alvo e corrige.
A amostragem imita um mouse de ~125 Hz (mediana medida 9,4 ms entre pontos).

- O ponto de clique é sorteado **dentro** do elemento (não no centro exato); em campos largos, mais perto do começo.
- Pausa antes do clique (~110 ms) e tempo de botão apertado (~95 ms) são sorteados.
- Ao voltar do teclado para o mouse, um deslocamento curto e uma pausa antes de mirar (gesto humano normal).

**Teclado.** Intervalo entre teclas log-normal (mediana ~150–190 ms), tempo de tecla apertada log-normal
(~85 ms), sobreposição (aperta a próxima antes de soltar a anterior), **Shift** apertado um pouco antes da letra
e solto um pouco depois, pausas maiores depois de espaço e pontuação, e pausas raras "de pensar".

**Estilo (o jeito de cada pessoa).** Todos os números acima ficam num `humano.Estilo`. O `humano.PADRAO` usa as
faixas largas de "uma pessoa qualquer": cada ação sorteia dentro delas, igual ao comportamento original.
`Estilo.sortear(semente)` cria o jeito de **uma** pessoa: valores próprios (mais rápida ou mais lenta para
digitar, mão com mais ou menos tremor, clica mais à esquerda ou mais ao centro...) dentro das faixas do padrão, com
variação estreita em volta deles. A mesma semente dá sempre o mesmo estilo; é assim que cada `Identidade` mantém o
mesmo comportamento em todas as sessões. Ver [identidades.md](identidades.md).

```python
Navegador(estilo=Estilo.sortear(42))     # ou Navegador(identidade=...), que já traz o estilo
```

**`humano.RAPIDO`** (exportado como `hazebrowser.RAPIDO`) é a ponta rápida dessa mesma faixa, não um estilo à
parte: mesmos limites de `Estilo.sortear`, só que sempre no lado ágil — uma pessoa rápida e decidida, não um
atalho que pula pausa. Medido ~20% mais rápido no clique e ~37% na digitação humana, sem diferença de nota nos
detectores (ver [desempenho.md](desempenho.md)).

## Modos de digitação

| Modo | Como | Quando usar |
|---|---|---|
| `humana` (padrão) | ritmo de pessoa, ~0,2 s por caractere | site que mede o ritmo de digitação |
| `rapida` | as mesmas teclas de verdade, sem pausa | site que só olha o resultado |

A rápida continua emitindo **teclas reais** (keydown/keypress/keyup), então máscara de campo funciona; ela só
perde o ritmo humano. Escolha na sessão inteira (`Navegador(digitacao="rapida")`), numa chamada
(`aba.digitar(..., modo="rapida")`) ou trocando `nav.digitacao`. Medido: um texto de ~25 caracteres sai em 0,5 s
na rápida (≈5 s na humana).

## As duas saídas

| Saída | Como o evento entra | Paralelo | Observação |
|---|---|---|---|
| `entrada="cdp"` (padrão) | `Input.dispatchMouseEvent` / `dispatchKeyEvent` do CDP (`isTrusted=true`) | **sim**, várias janelas | a janela pode ficar atrás de outras |
| `entrada="sistema"` | `SendInput` do Windows: cursor e teclado reais | não, 1 por vez | janela na frente; ninguém pode usar o PC; o motor para se o Chrome perder o foco |

As trajetórias, os tempos e o layout do teclado são **os mesmos** nos dois modos; muda só por onde o evento entra.

**Modo sistema — o que acontece por baixo.** O `SendInput` move o cursor físico e digita no desktop ativo do
Windows. Por isso só uma sessão por vez pode usá-lo. O motor calibra a conversão de coordenadas da página para
pixel físico da tela usando o primeiro `mousemove` real, e confere antes de cada ação que a janela do Chrome
está na frente — se não estiver, ele para, para não digitar em outro programa.

**Diferença conhecida.** A roda do mouse pelo CDP rola de uma vez (3 eventos para 3 "dentes"); a roda real anima
a rolagem (~60 eventos). O CDP não tem parâmetro para isso; o modo sistema anima.

## Layout real do teclado (`teclado.py`)

O site lê o layout com `navigator.keyboard.getLayoutMap()`. Se o robô digitasse `ç` com o `code` de um teclado
americano num Chrome ABNT2, o evento contradiria o layout. Por isso o layout vem do **próprio Windows**
(`ToUnicodeEx` em todas as teclas), igual ao que o Chrome usa. Acentos saem como na mão: tecla morta
(`´ ~ ^ \` ¨`) e depois a letra. Fora do Windows, cai no layout americano.
