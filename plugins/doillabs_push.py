# -*- coding: utf-8 -*-
# ============================================================
# DOILLABS Push — KiCad에서 원클릭 PCB 견적
# ============================================================
#
# 동작:
#   1) 현재 보드의 Gerber(동박/마스크/실크/페이스트/외곽) + Excellon 드릴 출력
#   2) ZIP으로 묶어 DOILLABS 보관함(/api/v1/tools/kicad-stash)에 업로드
#   3) 브라우저로 워크스페이스(?kicadUpload=<id>)를 열면 자동 분석·견적
#
# 프라이버시: 업로드된 ZIP은 서버 메모리에 최대 15분 보관 후 폐기되며,
#             워크스페이스가 1회 수령하는 즉시 삭제됩니다.
#
# 외부 의존성 없음 — KiCad 내장 Python(urllib)만 사용. KiCad 7/8/9 대응.
# 개발 서버 테스트: 환경변수 DOILLABS_BASE_URL=http://localhost:3001
# ============================================================

import json
import os
import ssl
import tempfile
import urllib.request
import uuid
import webbrowser
import zipfile

import pcbnew

BASE_URL = os.environ.get("DOILLABS_BASE_URL", "https://doillabs.com").rstrip("/")
STASH_ENDPOINT = BASE_URL + "/api/v1/tools/kicad-stash"
HTTP_TIMEOUT_SEC = 30


# ─── 사용자 메시지 (wx는 KiCad GUI에서만 존재 — 방어적 import) ───

def _message(text, title="DOILLABS Push", error=False):
    try:
        import wx
        style = wx.OK | (wx.ICON_ERROR if error else wx.ICON_INFORMATION)
        wx.MessageBox(text, title, style)
    except Exception:
        print("[DOILLABS Push] " + text)


# ─── Gerber/드릴 출력 ─────────────────────────────────────────

def _copper_layers(board):
    """동박 레이어 목록 — 층수에 따라 F.Cu, In1..InN, B.Cu"""
    count = board.GetCopperLayerCount()
    layers = [(pcbnew.F_Cu, "F_Cu")]
    for i in range(1, max(0, count - 1)):
        layer_id = getattr(pcbnew, "In%d_Cu" % i, None)
        if layer_id is not None:
            layers.append((layer_id, "In%d_Cu" % i))
    if count >= 2:
        layers.append((pcbnew.B_Cu, "B_Cu"))
    return layers


def _plot_gerbers(board, out_dir):
    """견적에 필요한 레이어를 Gerber(Protel 확장자)로 출력."""
    pctl = pcbnew.PLOT_CONTROLLER(board)
    popt = pctl.GetPlotOptions()

    popt.SetOutputDirectory(out_dir)
    popt.SetPlotFrameRef(False)
    popt.SetAutoScale(False)
    popt.SetScale(1)
    popt.SetMirror(False)
    popt.SetUseGerberAttributes(True)
    # .gtl/.gbl/.gts... 확장자 — DOILLABS 분류기가 확실히 인식
    popt.SetUseGerberProtelExtensions(True)
    popt.SetCreateGerberJobFile(False)
    popt.SetSubtractMaskFromSilk(False)
    # 버전에 따라 없는 옵션은 조용히 건너뜀
    try:
        popt.SetDrillMarksType(pcbnew.DRILL_MARKS_NO_DRILL_SHAPE)
    except Exception:
        try:
            popt.SetDrillMarksType(pcbnew.PCB_PLOT_PARAMS.NO_DRILL_SHAPE)
        except Exception:
            pass

    layers = _copper_layers(board) + [
        (pcbnew.F_Mask, "F_Mask"),
        (pcbnew.B_Mask, "B_Mask"),
        (pcbnew.F_SilkS, "F_SilkS"),
        (pcbnew.B_SilkS, "B_SilkS"),
        (pcbnew.F_Paste, "F_Paste"),
        (pcbnew.B_Paste, "B_Paste"),
        (pcbnew.Edge_Cuts, "Edge_Cuts"),
    ]

    for layer_id, name in layers:
        pctl.SetLayer(layer_id)
        pctl.OpenPlotfile(name, pcbnew.PLOT_FORMAT_GERBER, name)
        pctl.PlotLayer()
    pctl.ClosePlot()


def _write_drills(board, out_dir):
    """Excellon 드릴 파일(PTH+NPTH 병합, metric) 출력."""
    writer = pcbnew.EXCELLON_WRITER(board)
    try:
        origin = board.GetDesignSettings().GetAuxOrigin()
    except Exception:
        try:
            origin = pcbnew.VECTOR2I(0, 0)
        except Exception:
            origin = pcbnew.wxPoint(0, 0)
    # (mirror, minimalHeader, offset, mergePTHNPTH)
    writer.SetOptions(False, False, origin, True)
    writer.SetFormat(True)  # metric
    writer.CreateDrillandMapFilesSet(out_dir, True, False)


def _zip_dir(src_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(os.listdir(src_dir)):
            fpath = os.path.join(src_dir, fname)
            if os.path.isfile(fpath):
                zf.write(fpath, fname)


def _writable_output_dir(board_dir):
    """폴백 ZIP을 저장할 '쓰기 가능한' 폴더를 고른다.
    데모 보드처럼 Program Files 같은 읽기 전용 폴더에 보드가 있어도 안전하게 저장한다.
    """
    candidates = [
        board_dir,
        os.path.join(os.path.expanduser("~"), "Downloads"),
        os.path.expanduser("~"),
        tempfile.gettempdir(),
    ]
    for d in candidates:
        try:
            if d and os.path.isdir(d) and os.access(d, os.W_OK):
                return d
        except Exception:
            continue
    return tempfile.gettempdir()


# ─── 업로드 (multipart/form-data, 표준 라이브러리만) ─────────────

def _upload_zip(zip_path):
    """보관함에 ZIP 업로드 → uploadId 반환. 실패 시 예외."""
    with open(zip_path, "rb") as f:
        zip_bytes = f.read()

    boundary = "----DoillabsPush" + uuid.uuid4().hex
    head = (
        "--%s\r\n"
        'Content-Disposition: form-data; name="file"; filename="kicad-export.zip"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ) % boundary
    tail = "\r\n--%s--\r\n" % boundary
    body = head.encode("utf-8") + zip_bytes + tail.encode("utf-8")

    req = urllib.request.Request(
        STASH_ENDPOINT,
        data=body,
        method="POST",
        headers={
            "Content-Type": "multipart/form-data; boundary=%s" % boundary,
            "Content-Length": str(len(body)),
            "User-Agent": "DoillabsPush-KiCad/0.1",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC, context=ctx) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not payload.get("success") or not payload.get("data", {}).get("uploadId"):
        raise RuntimeError(payload.get("error") or "upload failed")
    return payload["data"]["uploadId"]


# ─── 액션 플러그인 ────────────────────────────────────────────

class DoillabsPushPlugin(pcbnew.ActionPlugin):
    def defaults(self):
        self.name = "DOILLABS Push — PCB 견적"
        self.category = "Manufacturing"
        self.description = "Gerber/Drill을 내보내 DOILLABS에서 즉시 견적을 받습니다."
        self.show_toolbar_button = True
        icon = os.path.join(os.path.dirname(__file__), "icon.png")
        if os.path.exists(icon):
            self.icon_file_name = icon

    def Run(self):
        board = pcbnew.GetBoard()
        if board is None or not board.GetFileName():
            _message("보드를 먼저 저장한 뒤 실행해 주세요.", error=True)
            return

        board_dir = os.path.dirname(os.path.abspath(board.GetFileName()))
        board_name = os.path.splitext(os.path.basename(board.GetFileName()))[0]

        try:
            with tempfile.TemporaryDirectory(prefix="doillabs_push_") as tmp:
                gerber_dir = os.path.join(tmp, "gerbers")
                os.makedirs(gerber_dir, exist_ok=True)

                _plot_gerbers(board, gerber_dir)
                _write_drills(board, gerber_dir)

                zip_path = os.path.join(tmp, "%s-doillabs.zip" % board_name)
                _zip_dir(gerber_dir, zip_path)

                try:
                    upload_id = _upload_zip(zip_path)
                except Exception as upload_err:
                    # 폴백: ZIP을 '쓰기 가능한' 폴더에 남기고 수동 업로드 안내.
                    # (보드가 읽기 전용 폴더에 있어도 안전 — 데모 보드 등)
                    out_dir = _writable_output_dir(board_dir)
                    fallback = os.path.join(out_dir, "%s-doillabs.zip" % board_name)
                    try:
                        with open(zip_path, "rb") as src, open(fallback, "wb") as dst:
                            dst.write(src.read())
                    except Exception:
                        fallback = "(저장 실패 — 브라우저에서 직접 업로드해 주세요)"
                    webbrowser.open(BASE_URL + "/workspace?utm_source=kicad_plugin")
                    _message(
                        "자동 전송에 실패해 브라우저만 열었습니다.\n"
                        "아래 위치에 저장된 ZIP을 직접 업로드해 주세요:\n%s\n\n(오류: %s)"
                        % (fallback, upload_err),
                        error=True,
                    )
                    return

            url = "%s/workspace?kicadUpload=%s&utm_source=kicad_plugin" % (BASE_URL, upload_id)
            webbrowser.open(url)
            _message(
                "전송 완료! 브라우저에서 분석·견적이 자동으로 시작됩니다.\n"
                "(전송 파일은 15분 뒤 자동 폐기되며, 수령 즉시 삭제됩니다)"
            )
        except Exception as err:
            _message("Gerber 내보내기에 실패했습니다:\n%s" % err, error=True)
