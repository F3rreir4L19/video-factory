# Experimentos audiovisuais P1-C

## O que já era configuração

- seleção `pf_dora` / `pm_alex` / `pm_santa`;
- cinco perfis, que no Kokoro atual aplicam somente velocidade;
- pausas e margem visual-first positiva.

Audio-first exigiu uma mudança pequena: captions deixaram de estar aninhadas na cena visual. O relógio das palavras não mudou.

## Matriz produzida

Todas as amostras de voz usam o mesmo texto, velocidade 1,0 e nenhum perfil alternativo. Todas as amostras de perfil usam `pf_dora`. Nos vídeos, voz, WAV, roteiro, composição, transições e palavras são iguais; apenas os cues visuais mudam.

| variante | offset lógico | duração planejada | SHA-256 |
|---|---:|---:|---|
| baseline | +500/+667/+400 ms | 22,966667 s | `8b3786146bd6245ba85b53e01bf4bd9ec934d0dd9465a710fd85368abb440bfe` |
| visual-first | +200 ms | 23,166667 s | `b65fc87f536b79e485c0733c50b6ebd884b6c120872c8502c86f8096d2704276` |
| audio-first | −133,333 ms | 23,500000 s | `56b5f0504afb1baab3e15cb5bc559f0e1466d6e873e2ec6b6bbe7af960b713f7` |

O pedido de −150 ms é quantizado ao frame mais próximo em 30 FPS. Nos três casos, QA confirmou decode, duração, limites de áudio, ausência de sobreposição de falas e captions no relógio original.

Avaliação humana posterior classificou audio-first em primeiro, baseline em segundo e visual-first em terceiro. MVP2-A usa −4 frames (−133,333 ms) para a história narrada; P1-B e o runner P1-C não tiveram seus defaults históricos alterados.

## Reproduzir

```bash
.venv/bin/video-factory run-p1c-experiments
```

Saída: `build/p1c-comparison/`. A segunda execução deve ter sete cache hits e zero etapas executadas.

