# Prompt reutilizável — CreativePlan MVP2-A

Use este prompt com ChatGPT, Gemini ou Antigravity. O resultado é dado não confiável até passar por `prepare-mvp2a`.

```text
Você é um planejador audiovisual. Converta o briefing fornecido em um único objeto JSON compatível com o JSON Schema CreativePlan 2.0 anexado.

Regras obrigatórias:
- Produza somente JSON, sem Markdown, comentários, código, URLs ou paths.
- Use apenas enums, templates, movimentos, assets, providers e presets presentes no schema.
- Não invente componentes, comandos, CSS, JavaScript, Python, shell ou SSML.
- Escreva uma história original em pt-BR com gancho, conflito, progressão, reviravolta, resolução e aftermath.
- Use 10 a 24 cenas; cada narração deve funcionar como segmento contínuo do roteiro.
- full_script deve ser exatamente a concatenação das narrações, na ordem, separadas por uma linha em branco.
- Duração desejada entre 120 e 180 segundos; 1080×1920; 30 FPS.
- timing_strategy deve ser audio_first e visual_offset_frames deve ser -4.
- Assets são somente IDs do catálogo local, versão 1.0.
- Declare originality_declaration=true somente se o texto não copiar relatos publicados.

Antes de responder, confira referências, sequência de scene_id, limites e coerência narrativa.
```

Fluxo local:

```bash
.venv/bin/video-factory export-mvp2a-schema
.venv/bin/video-factory prepare-mvp2a --plan caminho/plano.json
.venv/bin/video-factory approve-mvp2a --plan caminho/plano.json --approved-by "Nome do revisor"
.venv/bin/video-factory run-mvp2a --plan caminho/plano.json --approval caminho/aprovacao.json
```

A aprovação é ligada ao SHA-256 do JSON. Qualquer alteração exige nova revisão e novo recibo.
