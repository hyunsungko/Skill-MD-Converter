"""Say what this machine can do and what to run next. Changes nothing."""

import json
import shutil
import sys
from pathlib import Path

from . import detect
from .config import Config
from .setup_engines import GRANITE_MIN_MIB, NEEDED_MIB

SCRIPT = Path(__file__).resolve().parent.parent / "doc_to_context.py"
MERGED_CELL_NOTE = "병합 셀이 있는 표는 값이 다른 행이나 열에 붙어 틀리게 나올 수 있습니다 (granite가 표를 다시 읽는 단계가 없기 때문)."


def _quote(p: str | Path) -> str:
    s = str(p)
    return f'"{s}"' if " " in s else s


def _cli() -> str:
    return f"{_quote(sys.executable)} {_quote(SCRIPT)}"


def _free_mib(path: Path) -> int:
    while not path.exists() and path != path.parent:
        path = path.parent
    return int(shutil.disk_usage(path).free / (1 << 20))


def build_report(cfg: Config) -> dict:
    marker = detect.find_marker(cfg)
    granite = detect.find_granite(cfg)
    hwp = detect.find_hwp_tool(cfg)
    browser = detect.find_browser(cfg)
    soffice = detect.find_soffice(cfg)
    gpu = detect.gpu()
    uv = detect.find_uv()
    py = detect.find_venv_python()
    hancom = detect.find_hancom()
    granite_ready = bool(granite and gpu and gpu.free_mib >= GRANITE_MIN_MIB)

    full = bool(gpu and gpu.total_mib >= GRANITE_MIN_MIB)
    wanted = ["hwp-tool", "marker"] + (["granite"] if full else [])
    have = {"hwp-tool": hwp is not None, "marker": marker is not None, "granite": granite is not None}
    missing = [n for n in wanted if not have[n]]
    needed = sum(NEEDED_MIB[n] for n in missing)

    can: list[dict] = []
    cannot: list[dict] = []

    def add(types: str, ok: bool, how: str, reason: str, fix: str, note: str | None = None) -> None:
        if ok:
            can.append({"types": types, "how": how, "note": note})
        else:
            cannot.append({"types": types, "reason": reason, "fix": fix})

    add("HWP, HWPX", hwp is not None, "hwp-tool (한글 프로그램 없이 병합 셀 표까지 보존)",
        "hwp-tool 이 설치되어 있지 않습니다", "setup hwp-tool 으로 설치")
    pdf_note = None
    if marker and not granite_ready:
        pdf_note = MERGED_CELL_NOTE
        if granite and gpu and gpu.free_mib < GRANITE_MIN_MIB:
            pdf_note = f"granite는 있지만 GPU 빈 메모리가 {gpu.free_mib} MiB 라 지금은 못 씁니다 ({GRANITE_MIN_MIB} MiB 필요). " + MERGED_CELL_NOTE
    add("PDF", marker is not None, "Marker" + (" + granite (표 쪽만 다시 읽기)" if granite_ready else ""),
        "Marker 가 설치되어 있지 않습니다", "setup marker 로 설치", pdf_note)
    add("DOCX, PPTX, XLSX", marker is not None and browser is not None, "브라우저로 PDF를 만든 뒤 Marker",
        "Marker 가 없습니다" if not marker else "Chrome 이나 Edge 같은 브라우저를 찾지 못했습니다",
        "setup marker 로 설치" if not marker else "Chrome, Edge, Chromium 중 하나 설치")
    add("DOC, PPT, XLS", marker is not None and soffice is not None, "LibreOffice로 PDF를 만든 뒤 Marker",
        " · ".join([*([] if marker else ["Marker 가 없습니다"]), *([] if soffice else ["LibreOffice 를 찾지 못했습니다"])]),
        " · ".join([*([] if marker else ["setup marker 로 설치"]), *([] if soffice else ["LibreOffice 설치 (https://www.libreoffice.org)"])]))

    problems = []
    if not uv and not py:
        problems.append("설치 도구가 없습니다. uv(https://docs.astral.sh/uv/) 또는 Python 3.11~3.13 중 하나를 먼저 설치해야 setup 이 됩니다.")
    if missing and needed > (free := _free_mib(cfg.home)):
        problems.append(f"디스크 공간이 모자랍니다. 필요 약 {needed} MB, 남은 공간 {free} MB.")

    if full:
        recommend = {
            "profile": "full", "engines": wanted,
            "reason": f"NVIDIA GPU({gpu.name}, 메모리 {gpu.total_mib} MiB)가 있어 granite를 쓸 수 있습니다.",
            "caveat": (f"지금 GPU 빈 메모리는 {gpu.free_mib} MiB 입니다. granite는 시작 직전에 {GRANITE_MIN_MIB} MiB 가 비어 있어야 하며, "
                       "모자라면 그 쪽은 Marker 결과로 남고 결과 파일에 그렇게 적힙니다.") if gpu.free_mib < GRANITE_MIN_MIB else None,
        }
    else:
        why = ("NVIDIA GPU를 찾지 못했습니다." if not gpu
               else f"GPU 메모리가 {gpu.total_mib} MiB 로 granite에 필요한 {GRANITE_MIN_MIB} MiB 보다 적습니다.")
        recommend = {"profile": "light", "engines": wanted, "reason": why, "caveat": MERGED_CELL_NOTE}

    cli = _cli()
    nxt: list[str] = []
    if missing:
        nxt.append(f"{cli} setup {recommend['profile'] if missing == wanted else ' '.join(missing)}")
        if recommend["profile"] == "full" and missing == wanted:
            nxt.append(f"{cli} setup light    (granite 없이 Marker와 hwp-tool만. 내려받을 것이 훨씬 적지만 병합 표가 틀리게 나올 수 있습니다)")
        nxt.append("(받을 것과 라이선스를 보여 주고 y 를 물어봅니다. 묻지 않고 하려면 끝에 --yes)")
    else:
        nxt.append(f'{cli} convert "문서.pdf" -o AI_Context')
    nxt.append(f"{cli} doctor")

    return {
        "environment": {
            "os": sys.platform,
            "python": {"running": sys.version.split()[0], "venv_ready": str(py) if py else None},
            "uv": str(uv) if uv else None,
            "nvidia_gpu": {"name": gpu.name, "total_mib": gpu.total_mib, "free_mib": gpu.free_mib} if gpu else None,
            "browser": str(browser) if browser else None,
            "libreoffice": str(soffice) if soffice else None,
            "hancom": hancom if sys.platform == "win32" else None,
            "disk": {"home": str(cfg.home), "free_mib": _free_mib(cfg.home), "needed_mib": needed},
        },
        "engines": {
            "marker": str(marker) if marker else None,
            "granite": {"python": str(granite.python), "model": str(granite.model)} if granite else None,
            "hwp_tool": hwp,
        },
        "can": can,
        "cannot": cannot,
        "problems": problems,
        "recommend": recommend,
        "next": nxt,
    }


def _yes(v) -> str:
    return "있음" if v else "없음"


def render(r: dict) -> str:
    e = r["environment"]
    lines = ["== 이 컴퓨터 =="]
    lines.append(f"Python: {e['python']['running']}" + ("" if e["python"]["venv_ready"] else " (3.11~3.13 인터프리터는 못 찾음)" if not e["uv"] else ""))
    lines.append(f"uv: {_yes(e['uv'])}")
    g = e["nvidia_gpu"]
    lines.append(f"NVIDIA GPU: {g['name']}, 메모리 {g['total_mib']} MiB 중 빈 것 {g['free_mib']} MiB" if g else "NVIDIA GPU: 없음")
    lines.append(f"브라우저(Chrome/Edge): {_yes(e['browser'])}")
    lines.append(f"LibreOffice: {_yes(e['libreoffice'])}")
    if e["hancom"] is not None:
        lines.append(f"한컴 한글: {_yes(e['hancom'])} (없어도 됩니다. HWP 읽기에는 쓰지 않습니다)")
    d = e["disk"]
    lines.append(f"디스크: 남은 공간 {d['free_mib']} MB, 더 설치하려면 약 {d['needed_mib']} MB 필요 (설치 위치 {d['home']})")

    lines += ["", "== 지금 되는 것 =="]
    for c in r["can"] or [{"types": "(없음)", "how": "아무 엔진도 설치되어 있지 않습니다", "note": None}]:
        lines.append(f"- {c['types']}: {c['how']}")
        if c["note"]:
            lines.append(f"    주의: {c['note']}")

    lines += ["", "== 안 되는 것 =="]
    if not r["cannot"]:
        lines.append("- 없음")
    for c in r["cannot"]:
        lines.append(f"- {c['types']}: {c['reason']}. 해결: {c['fix']}")
    for p in r["problems"]:
        lines.append(f"- 문제: {p}")

    rec = r["recommend"]
    lines += ["", "== 이 환경에 권하는 구성 =="]
    lines.append(f"{rec['profile']}: {' + '.join(rec['engines'])}")
    lines.append(f"  이유: {rec['reason']}")
    if rec["caveat"]:
        lines.append(f"  알아 둘 점: {rec['caveat']}")

    lines += ["", "== 다음에 칠 명령 =="]
    lines += [f"  {c}" for c in r["next"]]
    lines.append("  (제거: setup --remove 이름)")
    return "\n".join(lines)


def run(cfg: Config, as_json: bool = False) -> int:
    report = build_report(cfg)
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report))
    return 0
