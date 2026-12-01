"""Find what is installed. Read-only: nothing here writes, installs or starts an engine."""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import Config

IS_WINDOWS = os.name == "nt"
MARKER_FILE = "installed.json"
VENV_PYTHONS = ("3.12", "3.11", "3.13", "3.10")


@dataclass(frozen=True)
class Granite:
    python: Path
    model: Path


@dataclass(frozen=True)
class Gpu:
    name: str
    total_mib: int
    free_mib: int


def engines_dir(cfg: Config) -> Path:
    return cfg.home / "engines"


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def venv_script(venv: Path, name: str) -> Path:
    return venv / (f"Scripts/{name}.exe" if IS_WINDOWS else f"bin/{name}")


def installed_marker(folder: Path) -> Path:
    return folder / MARKER_FILE


def _run_text(cmd: list[str], timeout: float = 15) -> str | None:
    try:
        done = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _first_existing(candidates) -> Path | None:
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    return None


def _which(*names: str) -> Path | None:
    for n in names:
        found = shutil.which(n)
        if found:
            return Path(found)
    return None


def _env_dirs(*names: str) -> list[Path]:
    return [Path(v) for v in (os.environ.get(n) for n in names) if v]


def find_marker(cfg: Config) -> Path | None:
    configured = cfg.path("marker")
    if configured:
        return configured if configured.is_file() else None
    folder = engines_dir(cfg) / "marker"
    exe = venv_script(folder / ".venv", "marker_single")
    if exe.is_file() and installed_marker(folder).is_file():
        return exe
    return None  # a marker_single on PATH may be another version: config.json is how to point at one


def find_granite(cfg: Config) -> Granite | None:
    given = cfg.path("granite")
    folder = given or engines_dir(cfg) / "granite"
    python = venv_python(folder / ".venv")
    model = folder / "model"
    if python.is_file() and (model / "model.safetensors").is_file() and (given or installed_marker(folder).is_file()):
        return Granite(python, model)
    return None


def hwp_tool_script(cfg: Config) -> Path:
    return engines_dir(cfg) / "hwp-tool" / "src" / "skills" / "hwp-tool" / "scripts" / "hwp_tool.py"


def find_hwp_tool(cfg: Config) -> list[str] | None:
    configured = cfg.path("hwp_tool")
    folder = engines_dir(cfg) / "hwp-tool"
    python = venv_python(folder / ".venv")
    if configured:
        if not configured.is_file():
            return None
        return [str(python if python.is_file() else sys.executable), str(configured)]
    script = hwp_tool_script(cfg)
    if python.is_file() and script.is_file() and installed_marker(folder).is_file():
        return [str(python), str(script)]
    return None


def find_browser(cfg: Config) -> Path | None:
    configured = cfg.path("browser")
    if configured:
        return configured if configured.is_file() else None
    if IS_WINDOWS:
        roots = _env_dirs("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
        rel = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
               "Chromium/Application/chrome.exe")
        found = _first_existing(r / p for p in rel for r in roots)
    elif sys.platform == "darwin":
        apps = Path("/Applications")
        found = _first_existing(apps / p for p in (
            "Google Chrome.app/Contents/MacOS/Google Chrome",
            "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "Chromium.app/Contents/MacOS/Chromium"))
    else:
        found = None
    return found or _which("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                           "microsoft-edge", "microsoft-edge-stable", "chrome")


def find_soffice(cfg: Config) -> Path | None:
    configured = cfg.path("soffice")
    if configured:
        return configured if configured.is_file() else None
    if IS_WINDOWS:
        found = _first_existing(r / "LibreOffice/program/soffice.exe" for r in _env_dirs("PROGRAMFILES", "PROGRAMFILES(X86)"))
    elif sys.platform == "darwin":
        found = _first_existing([Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")])
    else:
        found = None
    return found or _which("soffice", "libreoffice")


def _nvidia_smi() -> Path | None:
    found = _which("nvidia-smi")
    if found or not IS_WINDOWS:
        return found
    roots = _env_dirs("SYSTEMROOT", "PROGRAMFILES")
    return _first_existing(
        [r / "System32/nvidia-smi.exe" for r in roots] + [r / "NVIDIA Corporation/NVSMI/nvidia-smi.exe" for r in roots]
    )


def gpu() -> Gpu | None:
    """The NVIDIA GPU with the most free memory; None when there is none or it cannot be read."""
    exe = _nvidia_smi()
    if not exe:
        return None
    out = _run_text([str(exe), "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"])
    if not out:
        return None
    best = None
    for line in out.splitlines():
        parts = [p.strip() for p in line.rsplit(",", 2)]
        if len(parts) != 3:
            continue
        try:
            found = Gpu(parts[0], int(float(parts[1])), int(float(parts[2])))
        except ValueError:
            continue
        if best is None or found.free_mib > best.free_mib:
            best = found
    return best


def find_hancom() -> bool:
    """Windows only, read-only registry lookup of the Hancom automation class."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "HWPFrame.HwpObject"))
        return True
    except OSError:
        return False


def find_uv() -> Path | None:
    return _which("uv")


def _python_version(exe: str) -> tuple[int, int] | None:
    out = _run_text([exe, "-c", "import sys;print(sys.version_info[0],sys.version_info[1])"])
    try:
        major, minor = (out or "").split()
        return int(major), int(minor)
    except ValueError:
        return None


def find_venv_python() -> Path | None:
    """A Python 3.10-3.13 that is already on this machine (used when uv is absent)."""
    names = [f"python{v}" for v in VENV_PYTHONS] + ["python3", "python"]
    candidates = [Path(sys.executable)] + [p for p in (_which(n) for n in names) if p]
    for exe in candidates:
        version = _python_version(str(exe))
        if version and (3, 10) <= version <= (3, 13):
            return exe
    return None


def runtime_env(cfg: Config) -> dict[str, str]:
    """Environment for running an engine: downloads and caches stay under <home>, never in the user's profile."""
    cache = cfg.home / "cache"
    return {
        "HF_HOME": str(cache / "huggingface"),
        "XDG_CACHE_HOME": str(cache),
        "MODEL_CACHE_DIR": str(cache / "datalab" / "models"),
        "TORCH_HOME": str(cache / "torch"),
        "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
