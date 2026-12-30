"""JSON files that survive crashes: atomic writes, one backup, no silent wipes."""
import json
import os
import shutil
import time


def _read(path, default):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, type(default)):
        raise ValueError("unexpected data in " + path)
    return data


def load(path, default):
    try:
        return _read(path, default)
    except FileNotFoundError:
        return default
    except ValueError:  # damaged: keep a copy, then try the backup
        os.replace(path, f"{path}.corrupt-{time.time_ns()}")
        try:
            data = _read(path + ".bak", default)
        except (OSError, ValueError):
            return default
        shutil.copyfile(path + ".bak", path)
        return data


def save(path, data):
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)
