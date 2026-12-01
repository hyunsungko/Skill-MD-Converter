"""Stand-ins for the engines, so the pipeline is tested without any real engine installed.

A fake "PDF" is a text file: pages are separated by a form feed. A page that contains TABLE gets a Table block
from the fake Marker; a page that contains PIC gets a picture file and an image link.
"""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "doc-to-context" / "scripts"))
from d2c import config, engines  # noqa: E402

FAKE_MARKER = '''
import json, sys
from pathlib import Path
args = sys.argv[1:]
pdf = Path(args[0])
out = Path(args[args.index("--output_dir") + 1])
assert "--paginate_output" in args and args[args.index("--mode") + 1] == "fast"
pages = pdf.read_text(encoding="utf-8").split("\\f")
folder = out / pdf.stem
folder.mkdir(parents=True)
text, stats = "", []
for n, page in enumerate(pages):
    body = "marker:" + page
    if "PIC" in page:
        (folder / f"_page_{n}_Picture_1.jpeg").write_bytes(b"jpeg")
        body += f"\\n\\n![](_page_{n}_Picture_1.jpeg)"
    text += "{%d}" % n + "-" * 48 + "\\n\\n" + body + "\\n\\n"
    stats.append({"block_counts": [["Text", 1]] + ([["Table", 1]] if "TABLE" in page else [])})
(folder / (pdf.stem + ".md")).write_text(text, encoding="utf-8")
(folder / (pdf.stem + "_meta.json")).write_text(json.dumps({"page_stats": stats}), encoding="utf-8")
'''

# MODE lines in the pdf text steer the fake worker: DIE (exit after one page), SHORT (skip a page), HANG (spawn a child, then stall)
FAKE_WORKER = '''
import json, os, subprocess, sys, time
from pathlib import Path
pdf, model, note, pages = sys.argv[1:5]
text = Path(pdf).read_text(encoding="utf-8")
count = text.count("\\f") + 1
numbers = [int(n) for n in pages.split(",")] if pages else list(range(1, count + 1))
Path(os.environ["FAKE_LOG"]).open("a").write("started\\n")
def say(**e):
    print(json.dumps(e, ensure_ascii=False), flush=True)
say(loaded=0.1, total=len(numbers))
if "HANG" in text:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    Path(os.environ["FAKE_LOG"]).with_name("child.pid").write_text(str(child.pid))
    time.sleep(600)
for i, n in enumerate(numbers):
    if "DIE" in text and i == 1:
        sys.exit(3)
    if "SHORT" in text and i == len(numbers) - 1:
        break
    say(page=n, md="granite:%d" % n, seconds=0.1, peak_gib=1)
'''

FAKE_HWP = '''
import sys
from pathlib import Path
a = sys.argv[1:]
assert a[0] == "read"
src, out = Path(a[1]), Path(a[a.index("-o") + 1])
out.write_text("hwp:" + src.read_text(encoding="utf-8"), encoding="utf-8")
'''

FAKE_BROWSER = '''
import sys
from pathlib import Path
for a in sys.argv[1:]:
    if a.startswith("--print-to-pdf="):
        Path(a.split("=", 1)[1]).write_text("office page A\\fTABLE page B", encoding="utf-8")
'''


def launcher(folder: Path, name: str, source: str) -> Path:
    """An executable that runs a Python script, so a fake can stand where a real engine's executable would."""
    script = folder / f"{name}.py"
    script.write_text(source, encoding="utf-8")
    if os.name == "nt":
        exe = folder / f"{name}.cmd"
        exe.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="ascii")
    else:
        exe = folder / name
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="ascii")
        exe.chmod(0o755)
    return exe


def alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, errors="replace").stdout or ""
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class Machine:
    """Which fake engines exist. Change the attributes between runs."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.fakes = tmp / "fakes"
        self.fakes.mkdir()
        self.log = tmp / "worker.log"
        self.marker = launcher(self.fakes, "marker_single", FAKE_MARKER)
        self.browser = launcher(self.fakes, "browser", FAKE_BROWSER)
        self.hwp = [sys.executable, str(self.fakes / "hwp_tool.py")]
        (self.fakes / "hwp_tool.py").write_text(FAKE_HWP, encoding="utf-8")
        (self.fakes / "worker.py").write_text(FAKE_WORKER, encoding="utf-8")
        self.granite = SimpleNamespace(python=Path(sys.executable), model=tmp)
        self.free_mib = 24000
        self.has_marker = self.has_hwp = self.has_browser = True
        self.has_gpu = True
        self.cfg = config.Config(tmp / "home", {})

    def worker_starts(self) -> int:
        return self.log.read_text().count("started") if self.log.is_file() else 0

    def detect(self):
        m = self
        return SimpleNamespace(
            find_marker=lambda cfg: m.marker if m.has_marker else None,
            find_granite=lambda cfg: m.granite,
            find_hwp_tool=lambda cfg: m.hwp if m.has_hwp else None,
            find_browser=lambda cfg: m.browser if m.has_browser else None,
            find_soffice=lambda cfg: None,
            gpu=lambda: SimpleNamespace(name="fake", total_mib=24000, free_mib=m.free_mib) if m.has_gpu else None,
            runtime_env=lambda cfg: {"FAKE_LOG": str(m.log)},
        )


def install(monkeypatch, tmp_path: Path) -> Machine:
    machine = Machine(tmp_path)
    monkeypatch.setattr(engines, "detect_module", machine.detect)
    monkeypatch.setattr(engines, "WORKER", machine.fakes / "worker.py")
    return machine
