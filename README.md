# DOILLABS Push — one-click PCB quote from KiCad

[![KiCad 7/8/9](https://img.shields.io/badge/KiCad-7%20%7C%208%20%7C%209-blue)](https://www.kicad.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Export Gerber + Excellon drill files from the current board and get an instant
PCB quote at [DOILLABS](https://doillabs.com) — with a single toolbar click.

**One click does all of this:**

1. Plots copper / mask / silkscreen / paste / edge layers as Gerber (Protel extensions)
2. Writes an Excellon drill file (PTH + NPTH merged, metric)
3. Zips everything and uploads it over HTTPS
4. Opens your browser — the DOILLABS workspace receives the files automatically,
   analyzes the board, and shows an instant quote

## Privacy by design

- Files travel over **HTTPS** only
- The uploaded ZIP is kept **in server memory for at most 15 minutes**
- It is **deleted immediately** once your browser workspace receives it
- Nothing is stored unless *you* decide to request a quote

## Install

### From the KiCad Plugin and Content Manager (recommended)

`Tools → Plugin and Content Manager → search "DOILLABS Push" → Install`
*(pending listing approval)*

### Manual install

1. Download the latest release ZIP from the
   [Releases page](https://github.com/joo092174-crypto/doillabs-push-kicad/releases)
2. In KiCad: `Tools → Plugin and Content Manager → Install from File…`
3. Or copy `plugins/` content into your KiCad plugin directory
   (`PCB Editor → Tools → External Plugins → Open Plugin Directory`)

## Use

Open your board in the PCB Editor and press the **DOILLABS Push** toolbar button
(or `Tools → External Plugins → DOILLABS Push`). Your browser opens with the
analysis and quote. That's it.

- Base URL can be overridden with the `DOILLABS_BASE_URL` environment variable
  (useful for testing).
- If the upload fails, the ZIP is saved to a writable folder (e.g. Downloads)
  so you can upload it manually.

## Compatibility

KiCad 7, 8 and 9. Uses only the bundled Python standard library — no external
dependencies.

---

## 한국어 안내

KiCad에서 버튼 한 번으로 Gerber·드릴 파일을 내보내 [도일랩스](https://doillabs.com)
즉시 견적을 받는 플러그인입니다.

- 전송 파일은 서버 메모리에 **최대 15분**만 보관되며, 워크스페이스 수령 즉시 삭제됩니다.
- 설치: 위 Releases에서 ZIP 다운로드 → KiCad `도구 → 플러그인 및 콘텐츠 관리자 →
  파일에서 설치`, 또는 [설치 가이드](https://doillabs.com/tools/kicad) 참고.

## License

[MIT](LICENSE)
