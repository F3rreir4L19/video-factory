# Revisão humana pendente — P1-B

Status: **NOT_DONE**. QA técnico dos dois vídeos: **PASS**.

## Ataques e perfis

Escute primeiro os WAVs em `build/p1b/narration-samples/` sem olhar o nome do perfil. Registre naturalidade, ritmo e preferência. Depois compare, por cena, o WAV bruto em `build/p1b/*/audio/raw/`, o WAV composto em `renderer/public/generated/` e o MP4.

Preste atenção especial aos inícios `A ciência`, `Luz suave`, `Eu vejo`, `O caminho`, `Vento leve` e `Já perto`. Se a mesma fraqueza estiver no bruto, classifique como limitação do provider/segmentação; se surgir depois, registre regressão de processamento.

## Vídeos

- `build/video/video-factory-p1b-p1b-informative.mp4`
- `build/video/video-factory-p1b-p1b-story.mp4`

Verifique se fade/slide/crossfade/zoom têm função narrativa, se não há congelamento após a fala, se pausas dramáticas parecem deliberadas e se as captions acompanham a palavra durante overlaps. Frames centrais e de transição ficam em `build/p1b/*/qa/`.

## Decisão a registrar

- perfil preferido ou `nenhum`:
- ataques de frase aprovados: sim/não, com exemplos:
- timing informativo aprovado: sim/não:
- timing narrativo aprovado: sim/não:
- transições aprovadas: sim/não:
- captions durante transições aprovadas: sim/não:
- revisor e data:

