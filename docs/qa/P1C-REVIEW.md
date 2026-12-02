# Revisão humana — P1-C

Status de timing: **CONCLUÍDO**. QA técnico: **PASS**. Voz, perfil, captions e naturalidade continuam **NOT_DONE**.

Avaliação humana informada em 2026-12-01:

1. audio-first — preferido;
2. baseline — segundo;
3. visual-first — terceiro.

Para histórias narradas, usar provisoriamente audio-first em aproximadamente 133 ms, respeitando frames. As outras estratégias e defaults históricos permanecem disponíveis.

## 1. Voz

Escute os três WAVs em `build/p1c-comparison/audio/voices/` sem olhar o nome. Volume constante. Registre naturalidade, ataque, pronúncia e preferência.

## 2. Perfil

Escute os cinco WAVs em `audio/profiles/`. Todos usam `pf_dora`; a diferença aplicada é velocidade. Não atribua melhora de entonação sem ouvi-la.

## 3. Timing

Assista, nesta ordem, aos três MP4s em `video/`: `baseline`, `visual-first`, `audio-first`. Verifique ataque percebido, relação palavra/cue, captions e transições. No audio-first, a primeira palavra deve aparecer sobre a cena anterior antes da mudança visual.

## Decisão a registrar

- voz preferida ou `nenhuma`:
- perfil preferido ou `nenhum`:
- timing preferido: audio-first (registrado); ranking audio-first > baseline > visual-first
- fala ainda parece abrupta? exemplos:
- captions aprovadas nas três variantes: sim/não:
- revisor e data:

