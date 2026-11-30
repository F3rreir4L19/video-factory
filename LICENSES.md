# Licenças e origem

Verificação em 2026-11-30. Este arquivo é informativo, não aconselhamento jurídico.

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

Não foram usados foto, vídeo, música, voz remota ou outro asset de terceiros. Os visuais são CSS/SVG próprios; o roteiro neutro está versionado no fixture.

Auditoria final do runtime vencedor: `npm audit --omit=dev` reportou 0 vulnerabilidades e `pip check` reportou dependências consistentes. O experimento Motion Canvas reportou 4 vulnerabilidades (1 high, 3 moderate) na árvore Vite 5 exigida pelo peer de 3.17.2, sem correção automática compatível; ele não integra o runtime escolhido.

