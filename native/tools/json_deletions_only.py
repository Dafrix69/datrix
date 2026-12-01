#!/usr/bin/env python3
"""Assert that a new JSON file differs from an old JSON file strictly by deletions only.

Supports reading the old JSON from a git revision using `<rev>:<repo_rel_path>`
(e.g. `HEAD:native/tests/fixtures/contract.json`).
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path


def _is_windows_drive_path(spec: str) -> bool:
    return len(spec) >= 2 and spec[1] == ":" and spec[0].isalpha()


def _load_json(spec: str) -> object:
    if ":" in spec and not _is_windows_drive_path(spec):
        raw = subprocess.check_output(["git", "show", spec])
        return json.loads(raw.decode("utf-8"))
    return json.loads(Path(spec).read_text(encoding="utf-8"))


def _exact_equal(a: object, b: object) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        if math.isnan(a) and math.isnan(b):
            return True
        return a == b and math.copysign(1.0, a) == math.copysign(1.0, b)
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return False
        return all(_exact_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_exact_equal(x, y) for x, y in zip(a, b))
    return a == b


def _check_deletions_only(old: object, new: object, path: str = "$") -> tuple[int, int]:
    """Return (deleted_keys, deleted_items) or raise ValueError with exact path."""
    if type(old) is not type(new):
        raise ValueError(f"{path}: type changed {type(old).__name__} -> {type(new).__name__}")

    if isinstance(old, dict):
        assert isinstance(new, dict)
        added = [k for k in new if k not in old]
        if added:
            raise ValueError(f"{path}: unexpected added key(s): {added}")
        del_keys = len(old) - len(new)
        del_items = 0
        for k, new_val in new.items():
            dk, di = _check_deletions_only(old[k], new_val, f"{path}.{k}")
            del_keys += dk
            del_items += di
        return del_keys, del_items

    if isinstance(old, list):
        assert isinstance(new, list)
        i = 0
        for j, new_item in enumerate(new):
            while i < len(old) and not _exact_equal(old[i], new_item):
                i += 1
            if i == len(old):
                raise ValueError(f"{path}[{j}]: new item does not match any remaining item in old array in order")
            i += 1
        return 0, len(old) - len(new)

    if not _exact_equal(old, new):
        raise ValueError(f"{path}: primitive value changed ({old!r} -> {new!r})")
    return 0, 0


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python json_deletions_only.py <old_or_rev:path> <new_path>", file=sys.stderr)
        return 2

    old_obj = _load_json(sys.argv[1])
    new_obj = _load_json(sys.argv[2])
    try:
        del_keys, del_items = _check_deletions_only(old_obj, new_obj)
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    print(f"OK: deletions only (deleted_keys={del_keys}, deleted_items={del_items})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
