"""Where everything lives. One folder, one setting.

DOC_TO_CONTEXT_HOME (default ~/.doc-to-context) holds config.json and engines/.
config.json may point an engine at a place that already exists; nothing else in the code knows a path.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

ENGINE_KEYS = ("marker", "granite", "llama_server", "hwp_tool", "browser", "soffice")


class ConfigError(Exception):
    pass


def home() -> Path:
    return Path(os.environ.get("DOC_TO_CONTEXT_HOME") or Path.home() / ".doc-to-context").expanduser()


@dataclass(frozen=True)
class Config:
    home: Path
    paths: dict[str, str]

    def path(self, key: str) -> Path | None:
        value = self.paths.get(key)
        return Path(value).expanduser() if value else None


def load(where: Path | None = None) -> Config:
    where = where or home()
    file = where / "config.json"
    if not file.is_file():
        return Config(where, {})
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ConfigError(f"{file}: not valid JSON ({e})") from None
    paths = data.get("paths", {}) if isinstance(data, dict) else None
    if not isinstance(paths, dict) or not all(isinstance(v, str) for v in paths.values()):
        raise ConfigError(f'{file}: "paths" must map engine names to strings')
    unknown = sorted(set(paths) - set(ENGINE_KEYS))
    if unknown:
        raise ConfigError(f"{file}: unknown key {', '.join(unknown)} (use {', '.join(ENGINE_KEYS)})")
    return Config(where, paths)


def save_path(key: str, value: Path, where: Path | None = None) -> None:
    cfg = load(where)
    cfg.home.mkdir(parents=True, exist_ok=True)
    tmp = cfg.home / "config.json.tmp"
    tmp.write_text(json.dumps({"paths": {**cfg.paths, key: str(value)}}, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, cfg.home / "config.json")
