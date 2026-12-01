"""The three readers: Marker (PDF), granite-docling (table pages), hwp-tool (HWP/HWPX).

Each runs as a child process. A child that outlives its timeout, or this process, is stopped with its whole tree.
"""

import json
import os
import queue
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .pages import PICTURE_NOTE, EngineOutputError, Page, split_marker_pages

GRANITE_NEED_MIB = 14000
MARKER_TIMEOUT = 3600
HWP_TIMEOUT = 600
GRANITE_IDLE_TIMEOUT = 900  # no event for this long: a page that never finishes

WORKER = Path(__file__).with_name("granite_worker.py")


class EngineError(Exception):
    """The engine ran and failed, or could not produce a whole result."""


class EngineUnavailable(EngineError):
    """The engine is not installed, or this machine cannot run it right now."""


@dataclass(frozen=True)
class MarkerResult:
    pages: list[Page]
    tables: list[int]
    images: Path
    ocr: tuple[int, ...] = ()  # pages without a text layer


def detect_module():
    from . import detect

    return detect


def kill_tree(proc: subprocess.Popen) -> None:
    # On Windows a venv python.exe starts the real python as a child, so the process alone is not enough.
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            import signal

            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def _popen(cmd: list[str], env: dict | None = None, **kw) -> subprocess.Popen:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=env, encoding="utf-8", errors="replace", **extra, **kw)


def run_tree(cmd: list[str], timeout: float, env: dict | None = None) -> tuple[int, str]:
    """Run to the end and return (exit code, output tail). Stops the whole tree on timeout or Ctrl-C."""
    proc = _popen(cmd, env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        raise EngineError(f"{timeout:.0f}초 안에 끝나지 않아 멈췄습니다: {Path(cmd[0]).name}") from None
    except BaseException:
        kill_tree(proc)
        raise
    return proc.returncode, (out or "")[-1500:]


def run_marker(cfg: Config, pdf: Path, work: Path) -> MarkerResult:
    marker = detect_module().find_marker(cfg)
    if marker is None:
        raise EngineUnavailable("Marker가 없습니다. `setup marker`로 설치하거나 config.json에 marker 경로를 적으십시오")
    work.mkdir(parents=True, exist_ok=True)
    code, tail = run_tree([str(marker), str(pdf), "--mode", "fast", "--paginate_output", "--output_dir", str(work),
                           "--output_format", "markdown"], MARKER_TIMEOUT, detect_module().runtime_env(cfg))
    if code != 0:
        raise EngineError(f"Marker가 실패했습니다(exit {code}): {tail.strip()}")
    folder = work / pdf.stem
    md, meta = folder / f"{pdf.stem}.md", folder / f"{pdf.stem}_meta.json"
    if not md.is_file() or not meta.is_file():
        raise EngineError(f"Marker 출력 파일을 찾지 못했습니다: {folder}")
    try:
        stats = json.loads(meta.read_text(encoding="utf-8"))["page_stats"]
    except (ValueError, KeyError, TypeError) as e:
        raise EngineOutputError(f"Marker 출력을 읽지 못했습니다: {e}") from None
    pages, tables = split_marker_pages(md.read_text(encoding="utf-8"), stats)
    ocr = tuple(n for n, s in enumerate(stats, 1) if s.get("text_extraction_method", "pdftext") != "pdftext")
    return MarkerResult(pages, tables, folder, ocr)


def granite_check(cfg: Config):
    """(granite, "") when it can start now, else (None, reason in Korean)."""
    detect = detect_module()
    granite = detect.find_granite(cfg)
    if granite is None:
        return None, "granite가 설치되어 있지 않습니다"
    gpu = detect.gpu()
    if gpu is None:
        return None, "NVIDIA 그래픽 카드를 확인하지 못했습니다(nvidia-smi)"
    if gpu.free_mib < GRANITE_NEED_MIB:
        return None, f"그래픽 메모리가 모자랍니다(남은 것 {gpu.free_mib:,}MiB, 필요한 것 {GRANITE_NEED_MIB:,}MiB)"
    return granite, ""


def run_granite(cfg: Config, pdf: Path, pages: list[int] | None, log: Path | None = None,
                idle_timeout: float = GRANITE_IDLE_TIMEOUT, on_progress=None) -> dict[int, str]:
    """Read the given pages (1-based; None = all) and return {page: Markdown}. Anything short of every page is an error."""
    granite, why = granite_check(cfg)
    if granite is None:
        raise EngineUnavailable(why)
    detect = detect_module()
    cmd = [str(granite.python), "-X", "utf8", str(WORKER), str(pdf), str(granite.model), PICTURE_NOTE,
           ",".join(map(str, pages or []))]
    logfile = open(log, "w", encoding="utf-8") if log else subprocess.DEVNULL
    done: dict[int, str] = {}
    total, error = None, None
    try:
        proc = _popen(cmd, detect.runtime_env(cfg), stdout=subprocess.PIPE, stderr=logfile)
        lines: queue.Queue = queue.Queue()

        def pump():
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=pump, daemon=True).start()
        try:
            while True:
                try:
                    line = lines.get(timeout=idle_timeout)
                except queue.Empty:
                    raise EngineError(f"granite가 {idle_timeout:.0f}초 동안 아무 소식이 없어 멈췄습니다") from None
                if line is None:
                    break
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if "error" in event:
                    error = event["error"]
                elif "total" in event:
                    total = event["total"]
                elif "page" in event:
                    done[event["page"]] = event["md"]
                    if on_progress:
                        on_progress(len(done), total or 0, event["page"])
            proc.wait(timeout=60)
        finally:
            kill_tree(proc)
    finally:
        if log:
            logfile.close()
    want = set(pages) if pages else set(range(1, (total or 0) + 1))
    if proc.returncode != 0 or total is None or set(done) != want:
        detail = error or f"종료 코드 {proc.returncode}, 읽은 쪽 {len(done)}/{total}"
        raise EngineError(f"granite가 끝까지 읽지 못했습니다: {detail}")
    return done


def run_hwp_tool(cfg: Config, src: Path, out: Path) -> str:
    cmd = detect_module().find_hwp_tool(cfg)
    if cmd is None:
        raise EngineUnavailable("hwp-tool이 없습니다. `setup hwp-tool`로 설치하거나 config.json에 hwp_tool 경로를 적으십시오")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    # direct: without it a failed read is silently handed to another engine, which may be downloaded from npm
    code, tail = run_tree([*cmd, "read", str(src), "--engine", "direct", "-o", str(out)], HWP_TIMEOUT)
    if code != 0 or not out.is_file():
        raise EngineError(f"hwp-tool이 읽지 못했습니다(exit {code}): {tail.strip()}")
    return out.read_text(encoding="utf-8")
