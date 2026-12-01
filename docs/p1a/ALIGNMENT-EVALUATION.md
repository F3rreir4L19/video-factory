# Avaliação de alinhamento pt-BR — P1-A

Status estrutural da saída: **PASS**. Precisão temporal suficiente: **NOT_DONE**.

## Resultado implementado

O Kokoro ONNX v1.0 expõe durações previstas para cada fonema. O provider agrupa esses fonemas, contabiliza expansões como `2026` e projeta os limites nos tokens do roteiro. Resultado do vídeo:

- 42 palavras, cobertura lexical 100%, zero tokens não correspondidos;
- tempos finitos, monotônicos, sem sobreposição e dentro de 0–24 s;
- 10 grupos, máximo de 5 palavras e 29 caracteres observados;
- JSON canônico, SRT e ASS; captions queimadas usam o mesmo JSON.

Isso prova integridade e sincronia interna com a duração prevista pelo sintetizador. Não prova erro absoluto de boundary contra fala humana nem é confirmação independente do áudio. O próprio artefato registra `quality_status=NOT_DONE` e `independent_forced_alignment=false`.

## Comparação investigada

| opção | pt-BR | custo local | decisão |
|---|---|---|---|
| MFA 3.4.5 | modelo Portuguese com dialeto Brazil, dicionário/G2P brasileiros | ambiente Conda/Kaldi e snapshot do modelo | candidato principal para validação independente |
| WhisperX 3.8.6 | Wav2Vec2 XLSR-53 português genérico | checkpoint ~1,26 GB e stack Torch/Transformers | comparador/fallback, não default |
| duração Kokoro | exatamente a fala sintetizada | nenhum modelo adicional | implementado para captions; não recebe PASS de precisão |
| cena fixa | pt-BR indiferente | zero | fallback MVP1, sem destaque por palavra |

O Docker local não tinha daemon e o host não tinha Conda/Mamba; portanto MFA não foi executado neste ciclo. Instalar WhisperX na venv mínima adicionaria uma árvore pesada e ainda não criaria gold humano. Nenhum dos dois foi promovido apenas por ser instalável.

MFA publica `Evaluation: N/A` para o modelo Portuguese, e métricas de WER não são métricas de boundary. O artigo WhisperX não oferece avaliação multilíngue quantitativa de segmentação aplicável a pt-BR. Por isso, literatura e cobertura automática não autorizam PASS de precisão aqui.

## Gate humano proposto

Marcar manualmente os cerca de 84 limites de início/fim do fixture em Praat/Audacity e comparar MFA, WhisperX e duração Kokoro. Política inicial do projeto: mediana ≤66,7 ms, p95 ≤200 ms e nenhum erro >500 ms, sempre com 100% de cobertura. São thresholds do projeto, não benchmark publicado.

Fontes primárias: https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner/releases, https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner/blob/main/docs/source/installation.rst, https://mfa-models.readthedocs.io/en/latest/acoustic/index.html, https://mfa-models.readthedocs.io/en/latest/dictionary/Portuguese/index.html, https://github.com/m-bain/whisperX, https://github.com/m-bain/whisperX/blob/main/whisperx/alignment.py e https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-portuguese.
