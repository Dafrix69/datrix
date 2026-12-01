#!/usr/bin/env python3
"""Shrink native/spec/baseline/rpc/{requests,expected}.json and remap golden_rpc_passing.json.

Only whole steps matching the given method prefixes (or exact method names) are
removed; every kept step is verified to remain byte-for-byte identical.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _extract_array_elements(raw_text: str, path: Path) -> list[tuple[object, str]]:
    """Return [(parsed_value, exact_raw_slice), ...] for a top-level JSON array."""
    decoder = json.JSONDecoder()
    n = len(raw_text)
    pos = 0
    while pos < n and raw_text[pos].isspace():
        pos += 1
    if pos >= n or raw_text[pos] != "[":
        raise ValueError(f"{path}: expected top-level JSON array")
    pos += 1

    items: list[tuple[object, str]] = []
    while True:
        while pos < n and raw_text[pos].isspace():
            pos += 1
        if pos >= n:
            raise ValueError(f"{path}: unexpected EOF inside array")
        if raw_text[pos] == "]":
            break
        val, end = decoder.raw_decode(raw_text, pos)
        items.append((val, raw_text[pos:end]))
        pos = end
        while pos < n and raw_text[pos].isspace():
            pos += 1
        if pos < n and raw_text[pos] == ",":
            pos += 1
            continue
        if pos < n and raw_text[pos] == "]":
            break
        raise ValueError(f"{path}: unexpected token at offset {pos}")
    return items


def _matches(method: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if pat.endswith("."):
            if method.startswith(pat):
                return True
        elif method == pat:
            return True
    return False


def _verify_roundtrip(
    kept_indices: list[int],
    orig_req: list[tuple[object, str]],
    orig_exp: list[tuple[object, str]],
    new_req_text: str,
    new_exp_text: str,
    req_path: Path,
    exp_path: Path,
) -> None:
    new_req = _extract_array_elements(new_req_text, req_path)
    new_exp = _extract_array_elements(new_exp_text, exp_path)
    assert len(new_req) == len(kept_indices), f"requests count mismatch: {len(new_req)} != {len(kept_indices)}"
    assert len(new_exp) == len(kept_indices), f"expected count mismatch: {len(new_exp)} != {len(kept_indices)}"

    for new_i, old_i in enumerate(kept_indices):
        orig_r_val, orig_r_raw = orig_req[old_i]
        new_r_val, new_r_raw = new_req[new_i]
        assert new_r_raw == orig_r_raw, f"requests[{old_i} -> {new_i}] raw slice changed"
        assert json.dumps(new_r_val, sort_keys=True, ensure_ascii=False) == json.dumps(
            orig_r_val, sort_keys=True, ensure_ascii=False
        ), f"requests[{old_i} -> {new_i}] JSON changed"

        orig_e_val, orig_e_raw = orig_exp[old_i]
        new_e_val, new_e_raw = new_exp[new_i]
        assert new_e_raw == orig_e_raw, f"expected[{old_i} -> {new_i}] raw slice changed"
        assert json.dumps(new_e_val, sort_keys=True, ensure_ascii=False) == json.dumps(
            orig_e_val, sort_keys=True, ensure_ascii=False
        ), f"expected[{old_i} -> {new_i}] JSON changed"


def main() -> int:
    parser = argparse.ArgumentParser(description="Cut RPC baseline steps by method prefix or exact name.")
    parser.add_argument("--dry-run", action="store_true", help="Verify and report counts without writing files.")
    parser.add_argument("patterns", nargs="+", help="Method name or prefix ending with '.' (e.g. screener.)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    req_path = repo_root / "native" / "spec" / "baseline" / "rpc" / "requests.json"
    exp_path = repo_root / "native" / "spec" / "baseline" / "rpc" / "expected.json"
    pass_path = repo_root / "native" / "tests" / "fixtures" / "golden_rpc_passing.json"

    req_raw_text = req_path.read_text(encoding="utf-8")
    exp_raw_text = exp_path.read_text(encoding="utf-8")
    pass_obj = json.loads(pass_path.read_text(encoding="utf-8"))

    orig_req = _extract_array_elements(req_raw_text, req_path)
    orig_exp = _extract_array_elements(exp_raw_text, exp_path)
    if len(orig_req) != len(orig_exp):
        raise SystemExit(f"Length mismatch: requests={len(orig_req)} vs expected={len(orig_exp)}")

    kept_indices: list[int] = []
    old_to_new: dict[int, int] = {}
    for old_i, (req_val, _) in enumerate(orig_req):
        if not isinstance(req_val, dict) or not isinstance(req_val.get("method"), str):
            raise SystemExit(f"requests[{old_i}] missing string 'method'")
        if _matches(req_val["method"], args.patterns):
            continue
        old_to_new[old_i] = len(kept_indices)
        kept_indices.append(old_i)

    removed_count = len(orig_req) - len(kept_indices)
    new_req_text = "[\n" + ",\n".join(orig_req[i][1] for i in kept_indices) + "\n]"
    new_exp_text = "[\n" + ",\n".join(orig_exp[i][1] for i in kept_indices) + "\n]"

    orig_passing: list[int] = pass_obj["passing"]
    new_passing = [old_to_new[i] for i in orig_passing if i in old_to_new]
    new_pass_text = json.dumps({"passing": new_passing}, indent=4, ensure_ascii=False) + "\n"

    _verify_roundtrip(kept_indices, orig_req, orig_exp, new_req_text, new_exp_text, req_path, exp_path)

    if not args.dry_run:
        req_path.write_text(new_req_text, encoding="utf-8", newline="\n")
        exp_path.write_text(new_exp_text, encoding="utf-8", newline="\n")
        pass_path.write_text(new_pass_text, encoding="utf-8", newline="\n")

        _verify_roundtrip(
            kept_indices,
            orig_req,
            orig_exp,
            req_path.read_text(encoding="utf-8"),
            exp_path.read_text(encoding="utf-8"),
            req_path,
            exp_path,
        )
        reloaded_pass = json.loads(pass_path.read_text(encoding="utf-8"))
        assert reloaded_pass == {"passing": new_passing}, "golden_rpc_passing.json mismatch after write"

    print(
        f"Removed {removed_count} steps ({len(orig_req)} -> {len(kept_indices)}), "
        f"passing {len(orig_passing)} -> {len(new_passing)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
