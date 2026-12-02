# Licenças e origem

Verificação em 2026-12-01. Este arquivo é informativo, não aconselhamento jurídico.

| Componente | Versão usada | Licença/origem | Observação |
|---|---:|---|---|
| código deste repositório | 0.1.0 | MIT (`LICENSE`) | não inclui binários de terceiros |
| Python | 3.12.3 | PSF License v2 | runtime do Ubuntu |
| Pydantic | 2.12.5 | MIT | fixado em `pyproject.toml` |
| SQLite | 3 (stdlib) | domínio público | acessado por `sqlite3` da stdlib |
| Remotion | 4.0.548 | Remotion License, proprietária/source-available | Free License cobre indivíduo e organizações/equipes de até 3 pessoas, inclusive automação comercial; para não elegíveis, Automators custa US$0,01/render com mínimo de US$100/mês. Confirmar elegibilidade antes de uso organizacional. |
| React/React DOM | 19.2.1 | MIT | renderer |
| Motion Canvas | 3.17.2 | MIT | somente experimento comparativo; não é runtime vencedor |
| FFmpeg do Ubuntu | 6.1.1-3ubuntu5 | GPL habilitada neste build | executável externo; redistribuição/binário empacotado exige revisão. H.264/AAC podem envolver patentes conforme jurisdição. |
| eSpeak NG | 1.51 | GPL-3.0-or-later | binário Ubuntu extraído localmente; dados já presentes no host. Saída de voz criada a partir do roteiro próprio. |
| Kokoro-82M v1.0 | artefato SHA `beb0…df3a` | Apache-2.0 | pesos oficiais convertidos para ONNX; 326 MB, não versionados no Git |
| vozes Kokoro v1.0 | artefato SHA `bca6…bf7d` | Apache-2.0 conforme model card | 54 embeddings; P1-A usa `pf_dora` como candidata, não como voz aprovada |
| kokoro-onnx | 0.6.1 | MIT; wrapper comunitário | execução CPU local; não é mantido por hexgrad |
| ONNX Runtime | 1.32.0 | MIT | runtime CPU local |
| phonemizer | 3.6.0 | GPL-3.0-or-later | dependência de G2P do wrapper ONNX |
| espeakng-loader | 0.2.4 | wrapper MIT; eSpeak/dados GPL-3.0-or-later | distribui a biblioteca/dados usados pelo phonemizer |
| Chromium snap | 157.0.8103.38 | múltiplas licenças open source | executável do host, não redistribuído |
| pytest | 9.0.1 | MIT | somente desenvolvimento/teste |

Fontes oficiais:

- Remotion: https://www.remotion.dev/docs/license/faq e https://www.remotion.dev/docs/terms
- Remotion CLI/headless: https://www.remotion.dev/docs/cli/render
- Motion Canvas: https://github.com/motion-canvas/motion-canvas/blob/main/LICENSE
- Motion Canvas rendering: https://motioncanvas.io/docs/rendering/ e https://motioncanvas.io/docs/rendering/video/
- Pydantic: https://github.com/pydantic/pydantic/blob/main/LICENSE
- Python: https://docs.python.org/3/license.html
- SQLite: https://sqlite.org/copyright.html
- FFmpeg: https://ffmpeg.org/legal.html
- eSpeak NG: https://github.com/espeak-ng/espeak-ng/blob/master/COPYING
- Kokoro/model card/vozes: https://huggingface.co/hexgrad/Kokoro-82M e https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md
- kokoro-onnx: https://github.com/thewh1teagle/kokoro-onnx e https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1
- ONNX Runtime: https://github.com/microsoft/onnxruntime/blob/main/LICENSE
- phonemizer: https://github.com/bootphon/phonemizer/blob/master/LICENSE

Não foram usados foto, vídeo, música ou voz remota. Os visuais são CSS/SVG próprios; o roteiro neutro está versionado no fixture. Pesos e embeddings de voz locais são ativos de terceiros sob a licença declarada. Redistribuir um aplicativo/container fechado contendo `phonemizer`/eSpeak exige revisão de conformidade GPL e de eventuais direitos de personalidade da voz.

P1-B não adiciona dependência. As transições usam `Sequence`, `interpolate`, `Easing` e `calculateMetadata` do pacote core Remotion 4.0.548 já registrado; `@remotion/transitions` não foi instalado porque não estava no lockfile offline. A decisão está em `docs/adr/ADR-0003.md`.

P1-C também não adiciona dependência, modelo, voz remota ou asset. Reutiliza Kokoro/Remotion/FFmpeg já registrados e os três embeddings locais `pf_dora`, `pm_alex` e `pm_santa` do mesmo pacote de vozes.

MVP2-A não adiciona dependência, modelo ou mídia externa. Os seis assets do catálogo são formas CSS/SVG procedurais criadas neste repositório e cobertas pela licença MIT do projeto. O vídeo usa apenas roteiro original, fontes genéricas do host e a toolchain já registrada. O catálogo fixa `origin=project-authored`, `license=MIT` e `renderer=remotion-4.0.548`; referências remotas e paths de asset não fazem parte do contrato.

O adapter MVP2-A configura o ONNX Runtime 1.32.0 já registrado para CPU sequencial/determinística e um thread. Isso muda a configuração do provider, não adiciona pacote, modelo, codec ou licença.

Auditoria final do runtime vencedor: `npm audit --omit=dev` reportou 0 vulnerabilidades e `pip check` reportou dependências consistentes. O experimento Motion Canvas reportou 4 vulnerabilidades (1 high, 3 moderate) na árvore Vite 5 exigida pelo peer de 3.17.2, sem correção automática compatível; ele não integra o runtime escolhido.

