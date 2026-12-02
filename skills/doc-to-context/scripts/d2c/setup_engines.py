"""Install, re-check and remove engines. Everything lands under <home>; nothing else on the machine is changed.

An engine counts as installed only when its installed.json exists, and that file is written last. A run that
stops half way leaves no such file, so the next run picks the work up again instead of trusting leftovers.
"""

import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import detect
from .config import Config

HWP_COMMIT = "363d9d0d4ee6a08b6e00e5dcf5c76e0c3f8022f0"  # hyunsungko/hwp-tool 0.1.5
HWP_VERSION = "0.1.5"
HWP_URL = f"https://github.com/hyunsungko/hwp-tool/archive/{HWP_COMMIT}.zip"
HWP_SIZE = 8719160
HWP_SHA256 = "619d0339b4a5d9fdb7021ebdefb431513a1677ab1af3f0ba4a3c6cfee7ad5bb9"

MARKER_VERSION = "2.2.0"
# The combination that was tested. Marker leaves these open, and a newer set has broken an older Marker before.
MARKER_PINS = [f"marker-pdf=={MARKER_VERSION}", "indra-ocr==1.2.0", "surya-ocr==0.23.0", "pdftext==0.7.1",
               "torch==2.15.0", "torchvision==0.29.2", "transformers==5.24.1", "markdownify==1.2.4"]

GRANITE_REPO = "ibm-granite/granite-docling-v2-2b"
GRANITE_REVISION = "1a542535d21bf6cc423f9b0fa96e94641b65217a"
GRANITE_URL = f"https://huggingface.co/{GRANITE_REPO}/resolve/{GRANITE_REVISION}/"
# name -> (size in bytes, sha256 or None). Small config files are checked by size only.
GRANITE_FILES = {
    "config.json": (1798, None),
    "generation_config.json": (236, None),
    "processor_config.json": (789, None),
    "chat_template.jinja": (588, None),
    "tokenizer_config.json": (118519, None),
    "tokenizer.json": (13385514, "15021f1dcf6a15acdd41da0894165be39af26e75ca96b0bcd9db9a444fa62461"),
    "model.safetensors": (5367138000, "c2b92b0eb8d8d94b839f186d4fc6a622dca4e512ca893b5b191439db56cb86a3"),
}
GRANITE_MIN_MIB = 14000
GRANITE_PINS = ["torch==2.9.1+cu128", "torchvision==0.24.1+cu128"]
GRANITE_OTHERS = ["transformers==5.24.1", "docling-core==2.108.0", "accelerate", "pillow", "pypdfium2"]
CUDA_INDEX = "https://download.pytorch.org/whl/cu128"
CPU_INDEX = "https://download.pytorch.org/whl/cpu"

# Only what `read` imports: hwp-tool's own requirements.txt adds PyMuPDF (AGPL) on Windows for writing checks.
HWP_PINS = ["lxml>=5,<7", "olefile==0.47", "pillow>=10,<14"]

NAMES = ("hwp-tool", "marker", "granite")
ALIASES = {"hwp_tool": "hwp-tool", "hwp": "hwp-tool"}
PROFILES = {"light": ("hwp-tool", "marker"), "full": ("hwp-tool", "marker", "granite")}

NEEDED_MIB = {"hwp-tool": 600, "marker": 3000, "granite": 14000}
VENV_VERSIONS = ("3.12", "3.11", "3.13")


class SetupError(Exception):
    pass


class UsageError(SetupError):
    pass


@dataclass
class Plan:
    name: str
    state: str  # "ok" | "new" | "resume"


def say(text: str = "") -> None:
    print(text, flush=True)


def _human(mib: float) -> str:
    return f"{mib / 1024:.1f} GB" if mib >= 1024 else f"{mib:.0f} MB"


def _run(cmd: list[str], env: dict[str, str], cwd: Path | None = None, timeout: float | None = None) -> tuple[int, str]:
    try:
        done = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=cwd, timeout=timeout, encoding="utf-8", errors="replace",
        )
    except FileNotFoundError as e:
        return 127, str(e)
    except subprocess.TimeoutExpired:
        return 124, "시간 초과"
    return done.returncode, done.stdout or ""


def _must(cmd: list[str], env: dict[str, str], what: str) -> None:
    code, out = _run(cmd, env)
    if code != 0:
        tail = "\n".join(out.strip().splitlines()[-12:])
        raise SetupError(f"{what} 실패 (종료 코드 {code})\n{tail}")


def _fetch(url: str, part: Path, size: int, label: str) -> None:
    """Download into `part`, resuming a previous partial file. The caller verifies and renames."""
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have == size:
        return
    request = urllib.request.Request(url, headers={"User-Agent": "doc-to-context"})
    if have:
        request.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(request, timeout=60) as response:
        if have and response.status != 206:
            have = 0
        done, last = have, -1
        with open(part, "ab" if have else "wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                pct = done * 100 // size
                if size > (50 << 20) and pct // 10 != last // 10:
                    last = pct
                    say(f"    {label} {pct}%")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _is_link(p: Path) -> bool:
    if p.is_symlink():
        return True
    try:
        attrs = os.lstat(p).st_file_attributes  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return False
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _rmtree(path: Path) -> None:
    def onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=onerror)


def _write_marker(folder: Path, name: str, versions: dict[str, str]) -> None:
    tmp = folder / "installed.json.tmp"
    data = {"engine": name, "versions": versions, "installed_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, folder / detect.MARKER_FILE)


def _versions(folder: Path) -> dict:
    try:
        data = json.loads((folder / detect.MARKER_FILE).read_text(encoding="utf-8"))
        versions = data.get("versions")
    except (OSError, ValueError, AttributeError):
        return {}
    return versions if isinstance(versions, dict) else {}


def _clean_leftovers(folder: Path) -> None:
    for p in folder.iterdir():
        if p.name.endswith(".tmp") or p.name.endswith(".part"):
            _rmtree(p) if p.is_dir() else p.unlink()


class Context:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.engines = cfg.home / "engines"
        self.uv = detect.find_uv()
        self.gpu = detect.gpu()
        env = dict(os.environ)
        env.update(detect.runtime_env(cfg))
        env.update({
            "UV_PYTHON_NO_REGISTRY": "1",
            "UV_PYTHON_INSTALL_BIN": "0",
            "UV_PYTHON_INSTALL_DIR": str(cfg.home / "python"),
            "UV_CACHE_DIR": str(cfg.home / "cache" / "uv"),
            "PIP_CACHE_DIR": str(cfg.home / "cache" / "pip"),
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        })
        env.pop("VIRTUAL_ENV", None)
        self.env = env
        self.base_python = None if self.uv else detect.find_venv_python()

    def check_tooling(self) -> None:
        if not self.uv and not self.base_python:
            raise SetupError(
                "설치 도구가 없습니다. 다음 중 하나를 먼저 설치하세요.\n"
                "  - uv (https://docs.astral.sh/uv/) 권장\n"
                "  - Python 3.11~3.13 (venv와 pip 포함)"
            )

    def make_venv(self, venv: Path) -> Path:
        python = detect.venv_python(venv)
        if python.is_file() and _run([str(python), "-c", "pass"], self.env, timeout=60)[0] == 0:
            return python
        if venv.exists():
            _rmtree(venv)
        if self.uv:
            _must([str(self.uv), "venv", "--python", self._uv_python(), str(venv)], self.env, "가상환경 만들기")
        else:
            _must([str(self.base_python), "-m", "venv", str(venv)], self.env,
                  "가상환경 만들기 (venv가 없으면 python3-venv 같은 패키지를 설치하세요)")
        return python

    def _uv_python(self) -> str:
        # Prefer an interpreter that is already here; only fall back to a download into <home>/python.
        probe = {k: v for k, v in self.env.items() if k != "UV_PYTHON_INSTALL_DIR"}
        for version in VENV_VERSIONS:
            code, out = _run([str(self.uv), "python", "find", version, "--no-python-downloads"], probe, timeout=60)
            if code == 0 and out.strip():
                return out.strip().splitlines()[-1]
        return VENV_VERSIONS[0]

    def pip(self, python: Path, args: list[str], what: str, indexes: list[str] | None = None) -> None:
        extra: list[str] = []
        for url in indexes or []:
            extra += ["--extra-index-url", url]
        if self.uv:
            if indexes:
                extra += ["--index-strategy", "unsafe-best-match"]
            cmd = [str(self.uv), "pip", "install", "--python", str(python), *extra, *args]
        else:
            cmd = [str(python), "-m", "pip", "install", *extra, *args]
        _must(cmd, self.env, what)


def _marker_right(ctx: Context) -> bool:
    folder = ctx.engines / "marker"
    exe = detect.venv_script(folder / ".venv", "marker_single")
    return _versions(folder).get("marker-pdf") == MARKER_VERSION and exe.is_file()


def _granite_right(ctx: Context) -> bool:
    folder = ctx.engines / "granite"
    model = folder / "model"
    return (
        _versions(folder).get("model-revision") == GRANITE_REVISION
        and detect.venv_python(folder / ".venv").is_file()
        and all((model / n).is_file() and (model / n).stat().st_size == size for n, (size, _) in GRANITE_FILES.items())
    )


def _hwp_right(ctx: Context) -> bool:
    folder = ctx.engines / "hwp-tool"
    return (
        _versions(folder).get("commit") == HWP_COMMIT
        and detect.venv_python(folder / ".venv").is_file()
        and detect.hwp_tool_script(ctx.cfg).is_file()
    )


RIGHT = {"marker": _marker_right, "granite": _granite_right, "hwp-tool": _hwp_right}

DOWNLOADS = {
    "hwp-tool": [
        f"GitHub 보관 파일 hyunsungko/hwp-tool {HWP_VERSION} (고정 커밋 {HWP_COMMIT[:7]}, 약 9 MB)",
        "PyPI 패키지: lxml, olefile, pillow (읽기에 쓰는 것만)",
    ],
    "marker": [
        f"PyPI 패키지 marker-pdf {MARKER_VERSION}와 의존 패키지 (PyTorch 포함, 약 1 GB)",
        "Marker 모델 가중치 (Hugging Face datalab-to/indra-ocr, 약 120 MB, 설치 점검 때 지금 받습니다)",
    ],
    "granite": [
        f"모델 {GRANITE_REPO} (Hugging Face, 약 5.4 GB, sha256 확인)",
        "PyPI 패키지: torch 2.9.1 (CUDA 12.8), torchvision 0.24.1, transformers 5.24.1, docling-core 2.108.0, accelerate, pillow, pypdfium2 (약 8 GB)",
    ],
}
LICENCES = {
    "hwp-tool": ["hwp-tool: MIT"],
    "marker": [
        "Marker 코드: Apache-2.0",
        "Marker 모델 가중치: 수정된 OpenRAIL-M. 매출 또는 투자 유치액이 US$5M를 넘는 조직은 쓸 수 없고, 제작사와 경쟁하는 제품에도 쓸 수 없습니다.",
    ],
    "granite": ["granite-docling v2 2B: Apache-2.0", "PyTorch: BSD-3-Clause, transformers: Apache-2.0"],
}


def expand(names: list[str]) -> list[str]:
    out: list[str] = []
    for raw in names:
        key = raw.lower()
        for n in PROFILES.get(key) or (ALIASES.get(key, key),):
            if n not in NAMES:
                raise UsageError(f"알 수 없는 이름: {raw} (쓸 수 있는 것: {', '.join(NAMES)}, light, full)")
            if n not in out:
                out.append(n)
    return out


def _free_mib(path: Path) -> float:
    while not path.exists() and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path).free / (1 << 20)


def _consent(yes: bool) -> bool:
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        raise UsageError("이 환경에서는 물어볼 수 없습니다. 위 내용에 동의하면 --yes 를 붙여 다시 실행하세요. 아무것도 바꾸지 않았습니다.")
    return input("진행할까요? [y/N] ").strip().lower() in ("y", "yes")


def _extract(archive: Path, dest: Path) -> None:
    if dest.exists():
        _rmtree(dest)
    dest.mkdir(parents=True)
    root = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            target = (root / member.filename).resolve()
            if root != target and root not in target.parents:
                raise SetupError("보관 파일에 폴더 밖을 가리키는 경로가 있습니다. 설치를 중단했습니다.")
        tops = {n.split("/", 1)[0] for n in z.namelist()}
        if len(tops) != 1:
            raise SetupError("보관 파일 모양이 예상과 다릅니다.")
        z.extractall(root)
    inner = root / tops.pop()
    for child in inner.iterdir():
        os.replace(child, root / child.name)
    inner.rmdir()


def _install_hwp(ctx: Context) -> list[str]:
    folder = ctx.engines / "hwp-tool"
    folder.mkdir(parents=True, exist_ok=True)
    _clean_leftovers(folder)
    src = folder / "src"
    if _versions(folder).get("commit") != HWP_COMMIT or not detect.hwp_tool_script(ctx.cfg).is_file():
        part = folder / "archive.zip.part"
        say("  보관 파일 받는 중")
        _fetch(HWP_URL, part, HWP_SIZE, "hwp-tool")
        if _sha256(part) != HWP_SHA256:
            part.unlink()
            raise SetupError("내려받은 hwp-tool 보관 파일의 sha256이 고정값과 다릅니다. 받은 파일을 지우고 중단했습니다.")
        tmp = folder / "src.tmp"
        _extract(part, tmp)
        part.unlink()
        if src.exists():
            _rmtree(src)
        os.replace(tmp, src)
    python = ctx.make_venv(folder / ".venv")
    say("  의존 패키지 설치 중")
    ctx.pip(python, HWP_PINS, "hwp-tool 의존 패키지 설치")
    script = detect.hwp_tool_script(ctx.cfg)
    sample = script.parent / "data" / "caption_table.hwp"
    out = folder / "smoke.md.tmp"
    code, text = _run([str(python), str(script), "read", str(sample), "--engine", "direct", "-o", str(out)], ctx.env, timeout=120)
    ok = code == 0 and out.is_file() and "표1" in out.read_text(encoding="utf-8", errors="replace")
    if out.exists():
        out.unlink()
    if not ok:
        raise SetupError(f"점검 실패: hwp_tool.py read 가 견본 HWP를 읽지 못했습니다.\n{text[-600:]}")
    _write_marker(folder, "hwp-tool", {"hwp-tool": HWP_VERSION, "commit": HWP_COMMIT})
    return ["hwp_tool.py read 로 견본 HWP를 읽어 표가 나오는 것 확인 (한글 프로그램 없이)"]


def _tiny_pdf() -> bytes:
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    ]
    stream = b"BT /F1 18 Tf 20 100 Td (doc-to-context check) Tj ET"
    objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def _install_marker(ctx: Context) -> list[str]:
    folder = ctx.engines / "marker"
    folder.mkdir(parents=True, exist_ok=True)
    _clean_leftovers(folder)
    python = ctx.make_venv(folder / ".venv")
    say("  패키지 설치 중 (몇 분 걸릴 수 있습니다)")
    cpu_torch = sys.platform.startswith("linux") and ctx.gpu is None
    if cpu_torch:
        ctx.pip(python, ["torch==2.15.0", "torchvision==0.29.2"], "PyTorch(CPU용) 설치", indexes=[CPU_INDEX])
    ctx.pip(python, MARKER_PINS, "marker-pdf 설치")
    exe = detect.venv_script(folder / ".venv", "marker_single")
    code, text = _run([str(exe), "--help"], ctx.env, timeout=300)
    if code != 0 or "Usage" not in text:
        raise SetupError(f"점검 실패: marker_single --help\n{text[-600:]}")
    checks = ["marker_single --help"]
    if cpu_torch:
        code, _ = _run([str(python), "-c", "import sys,torch;sys.exit(1 if torch.version.cuda else 0)"], ctx.env, timeout=120)
        if code != 0:
            raise SetupError("NVIDIA GPU가 없는데 GPU용 PyTorch가 설치되었습니다. setup --remove marker 로 지우고 다시 시도하세요.")
        checks.append("GPU용 PyTorch가 아님을 확인")
    say("  모델 가중치를 받으며 견본 PDF 한 쪽을 변환해 점검 중")
    work = folder / "smoke.tmp"
    if work.exists():
        _rmtree(work)
    work.mkdir()
    pdf = work / "check.pdf"
    pdf.write_bytes(_tiny_pdf())
    code, text = _run(
        [str(exe), str(pdf), "--mode", "fast", "--paginate_output", "--output_dir", str(work / "out"), "--output_format", "markdown"],
        ctx.env, timeout=1800,
    )
    md = work / "out" / "check" / "check.md"
    ok = code == 0 and md.is_file() and "doc-to-context" in md.read_text(encoding="utf-8", errors="replace")
    _rmtree(work)
    if not ok:
        raise SetupError(f"점검 실패: 견본 PDF 변환\n{text[-800:]}")
    checks.append("견본 PDF를 변환해 글자가 나오는 것 확인 (모델 가중치 받음)")
    _write_marker(folder, "marker", {"marker-pdf": MARKER_VERSION})
    return checks


def _install_granite(ctx: Context) -> list[str]:
    folder = ctx.engines / "granite"
    folder.mkdir(parents=True, exist_ok=True)
    _clean_leftovers(folder)
    model = folder / "model"
    model.mkdir(exist_ok=True)
    for name, (size, sha) in GRANITE_FILES.items():
        target = model / name
        if target.is_file() and target.stat().st_size == size and (sha is None or _sha256(target) == sha):
            continue
        part = model / (name + ".part")
        say(f"  받는 중: {name}")
        _fetch(GRANITE_URL + name, part, size, name)
        if part.stat().st_size != size or (sha and _sha256(part) != sha):
            part.unlink()
            raise SetupError(f"{name} 의 크기나 sha256이 고정값과 다릅니다. 받은 파일을 지우고 중단했습니다.")
        os.replace(part, target)
    python = ctx.make_venv(folder / ".venv")
    say("  패키지 설치 중 (몇 분 걸릴 수 있습니다)")
    ctx.pip(python, GRANITE_PINS, "PyTorch(CUDA 12.8) 설치", indexes=[CUDA_INDEX])
    ctx.pip(python, GRANITE_OTHERS, "granite 의존 패키지 설치")
    code, text = _run([str(python), "-c", "import torch,transformers;print(torch.cuda.is_available())"], ctx.env, timeout=300)
    if code != 0 or text.strip().splitlines()[-1:] != ["True"]:
        raise SetupError(f"점검 실패: torch와 transformers를 불러오고 CUDA를 쓸 수 있어야 합니다.\n{text[-600:]}")
    _write_marker(folder, "granite", {
        "model-revision": GRANITE_REVISION, "torch": "2.9.1+cu128", "transformers": "5.24.1", "docling-core": "2.108.0",
    })
    return ["torch, transformers를 불러오고 torch.cuda 가 켜지는 것 확인", "model.safetensors sha256 확인"]


INSTALLERS = {"hwp-tool": _install_hwp, "marker": _install_marker, "granite": _install_granite}


def run(cfg: Config, names: list[str], yes: bool, remove: bool = False) -> int:
    """Exit codes: 0 done, 1 something failed or was declined, 2 bad arguments or no way to ask."""
    try:
        if not names:
            raise UsageError(f"설치할 이름을 주세요: {', '.join(NAMES)}, light, full")
        return _remove(cfg, names, yes) if remove else _install(cfg, names, yes)
    except UsageError as e:
        say(str(e))
        return 2
    except SetupError as e:
        say(str(e))
        return 1


def _install(cfg: Config, raw: list[str], yes: bool) -> int:
    names = expand(raw)
    ctx = Context(cfg)
    plans = []
    for n in names:
        state = "ok" if RIGHT[n](ctx) else ("resume" if (ctx.engines / n).exists() else "new")
        plans.append(Plan(n, state))
    todo = [p for p in plans if p.state != "ok"]
    say(f"설치 위치: {ctx.engines}")
    for p in plans:
        label = {"ok": "이미 맞게 설치됨, 건너뜀", "new": "새로 설치", "resume": "하다 만 설치를 이어서 진행"}[p.state]
        say(f"\n[{p.name}] {label}")
        if p.state != "ok":
            for line in DOWNLOADS[p.name]:
                say(f"  받는 것: {line}")
            for line in LICENCES[p.name]:
                say(f"  라이선스: {line}")
            say(f"  디스크: 약 {_human(NEEDED_MIB[p.name])}")
    if not todo:
        say("\n할 일이 없습니다. 모두 이미 설치되어 있습니다.")
        return 0
    ctx.check_tooling()
    if any(p.name == "granite" for p in todo):
        if ctx.gpu is None:
            raise SetupError("granite는 NVIDIA GPU가 있어야 합니다. 이 컴퓨터에서는 nvidia-smi 로 GPU를 읽지 못했습니다. 아무것도 설치하지 않았습니다.")
        if ctx.gpu.total_mib < GRANITE_MIN_MIB:
            raise SetupError(
                f"granite는 GPU 메모리 {GRANITE_MIN_MIB} MiB 이상이 필요한데 {ctx.gpu.name} 는 전체 {ctx.gpu.total_mib} MiB 입니다. "
                "아무것도 설치하지 않았습니다."
            )
    need = sum(NEEDED_MIB[p.name] for p in todo)
    free = _free_mib(cfg.home)
    say(f"\n필요한 디스크 약 {_human(need)}, 남은 공간 {_human(free)}")
    if free < need:
        raise SetupError("디스크 공간이 모자랍니다. 공간을 비운 뒤 다시 실행하세요. 아무것도 설치하지 않았습니다.")
    if not _consent(yes):
        say("취소했습니다. 아무것도 설치하지 않았습니다.")
        return 1
    failed = 0
    for p in todo:
        say(f"\n== {p.name} 설치 ==")
        try:
            checks = INSTALLERS[p.name](ctx)
        except SetupError as e:
            failed += 1
            say(f"  실패: {e}")
            continue
        for c in checks:
            say(f"  점검 통과: {c}")
    say("\n결과")
    for p in plans:
        done = RIGHT[p.name](ctx)
        say(f"  {p.name}: " + ("건너뜀 (이미 맞음)" if p.state == "ok" else "설치됨" if done else "실패"))
    return 1 if failed else 0


def _remove(cfg: Config, raw: list[str], yes: bool) -> int:
    names = []
    for r in raw:
        n = ALIASES.get(r.lower(), r.lower())
        if n not in NAMES:
            raise UsageError(f"--remove 는 엔진 이름만 받습니다: {', '.join(NAMES)}")
        names.append(n)
    root = Path(os.path.realpath(cfg.home / "engines"))
    targets = []
    for n in names:
        folder = cfg.home / "engines" / n
        if not (folder.exists() or folder.is_symlink()):
            say(f"[{n}] 없습니다.")
            continue
        if Path(os.path.realpath(folder)).parent != root or _is_link(folder):
            raise SetupError(f"[{n}] {folder} 는 엔진 폴더({root}) 밖을 가리키거나 바로가기입니다. 지우지 않습니다.")
        files = list(folder.rglob("*"))
        link = next((p for p in files if _is_link(p)), None)
        if link:
            raise SetupError(f"[{n}] 폴더 안에 바로가기가 있어 지우지 않습니다: {link}")
        targets.append((n, folder, sum(p.stat().st_size for p in files if p.is_file())))
    if not targets:
        return 0
    for _, folder, size in targets:
        say(f"지울 폴더: {folder} ({_human(size / (1 << 20))})")
    say(f"내려받기 캐시({cfg.home / 'cache'})는 그대로 둡니다.")
    if not _consent(yes):
        say("취소했습니다. 아무것도 지우지 않았습니다.")
        return 1
    for n, folder, _ in targets:
        _rmtree(folder)
        say(f"[{n}] 지웠습니다.")
    return 0
