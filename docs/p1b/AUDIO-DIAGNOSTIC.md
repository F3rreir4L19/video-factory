# Diagnóstico de ataques de frase

Data: 2026-12-01. Resultado: **PASS para integridade temporal do pipeline; NOT_DONE para naturalidade perceptual**.

## Hipóteses verificadas

O caminho P1-A foi inspecionado do `create_timed` ao MP4. Não existe `silenceremove`, `-ss`, `itsoffset`, fade ou crossfade de áudio. O filtro por cena era `apad,atrim=duration=8`; como o provider rejeitava áudio maior que o slot antes do filtro, ele cortava apenas padding. O mux copiava o AAC sem offset.

No artefato existente, o primeiro sample ativo apareceu aproximadamente em 37 ms no WAV de cena, WAV agregado, MP4 base e MP4 final. O primeiro timing previsto pelo modelo estava em aproximadamente 54 ms. Não foi observado lag entre as etapas. Logo, não há evidência de que FFmpeg, Remotion, mux ou transição tenham removido o início.

O ataque original tem pouquíssima folga: o próprio Kokoro começa a energia útil em cerca de 35–58 ms nos testes exploratórios com vogais, consoantes suaves e frases curtas (`A árvore`, `O horizonte`, `Luz suave`, `Vento leve`, `Eu vi`, `Já foi`). Isso é compatível com a percepção de ataque fraco, sem provar fonema natural.

## Correção P1-B

P1-B preserva cada WAV bruto e posiciona fala após margem configurável de no mínimo 100 ms. A margem desloca os timestamps pela mesma quantidade; não recorta nem inventa áudio. O compositor recusa qualquer duração que não acomode `lead + fala + tail` e nunca usa crossfade na narração.

`audio-boundary-report.json` compara o primeiro/último sample ativo (-60 dB relativo) em:

1. WAV bruto Kokoro;
2. WAV composto 48 kHz;
3. áudio decodificado do MP4 final.

Nos seis segmentos dos dois demos, onset e final ficaram dentro da tolerância de 80 ms e todos os guards passaram. Exemplos:

- informativo cena 1: bruto 0,037083 s; composto/final 0,237021 s;
- história cena 1: bruto 0,037292 s; composto 0,537188 s; MP4 0,537188 s;
- história cena 3: composto 0,437104 s; MP4 0,436479 s.

O método prova preservação temporal, mas não avalia sotaque, articulação ou naturalidade. A escuta lado a lado continua obrigatória e não foi convertida em PASS.

