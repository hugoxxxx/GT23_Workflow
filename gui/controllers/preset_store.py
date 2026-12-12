"""Serialize changes to one preset across application instances."""
import json
import os
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

Presets = dict[str, Any]
_MISSING = object()


def empty_presets() -> Presets:
    return {"border": {}, "metadata": {}, "films": {}}


def load(path: Path) -> Presets:
    defaults = empty_presets()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults
    except (ValueError, RecursionError) as exc:
        raise OSError(f"无法读取预设 {path}: {exc}") from exc
    if not isinstance(data, dict) or any(not isinstance(data.get(k, {}), dict) for k in defaults):
        raise OSError(f"预设文件结构无效 / Invalid presets: {path}")
    return {**defaults, **data}


@contextmanager
def _exclusive(path: Path) -> Iterator[None]:
    # A stable sibling stays locked even when the JSON file is replaced.
    with path.with_suffix(path.suffix + ".lock").open("a+b") as handle:
        handle.seek(0)
        fd = handle.fileno()
        if sys.platform == "win32":
            import msvcrt
        else:
            import fcntl
        deadline = time.monotonic() + 0.5
        while True:
            try:
                if sys.platform == "win32":
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise OSError("预设文件正忙，请重试 / Presets busy, retry") from exc
                time.sleep(0.01)
        yield  # Closing the handle releases the lock, including on exceptions.


def update(path: Path, snapshot: Presets, group: str, name: str, value: dict | None) -> Presets:
    with _exclusive(path):
        data = load(path)
        entries = data[group]
        if entries.get(name, _MISSING) != snapshot[group].get(name, _MISSING):
            raise OSError(f"预设已在其他窗口更改，请重新加载 / Preset changed: {name}")
        if value is None:
            entries.pop(name, None)
        else:
            if group == "films" and any(k.casefold() == name.casefold() for k in entries):
                raise OSError(f"胶片已存在 / Film already exists: {name}")
            entries[name] = value
        try:
            payload = json.dumps(data, indent=4, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise OSError(f"预设数据无效 / Invalid preset: {exc}") from exc
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
                temporary = Path(staged.name)
                staged.write(payload.encode("utf-8"))
                staged.flush()
                os.fsync(staged.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return json.loads(payload)
