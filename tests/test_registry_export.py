#!/usr/bin/env python3
"""The committed registry.json must match the CLI registry exactly.

Regenerate with: python3 tools/export-registry.py
The comparison ignores only `updated` (export date) — every hook
field, evidence class and definition must be identical.
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_exporter():
    path = os.path.join(ROOT, "tools", "export-registry.py")
    spec = importlib.util.spec_from_file_location("export_registry", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


export_registry = _load_exporter()


def main():
    checks = 0
    failures = []

    def check(cond, label):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(label)

    common = export_registry.load_common()
    expected = export_registry.build_document(common)
    with open(os.path.join(ROOT, "registry.json")) as f:
        committed = json.load(f)

    check(committed["schema"] == "xahau-known-hooks/1", "schema id")
    check(committed["hooks"] == expected["hooks"],
          "hooks array matches CLI REGISTRY exactly")
    check(committed["evidence_classes"] == expected["evidence_classes"],
          "evidence class definitions match")
    check(len(committed["hooks"]) == len(common.REGISTRY),
          "entry count matches CLI registry")
    ids = [h["id"] for h in committed["hooks"]]
    check(len(ids) == len(set(ids)), "entry ids unique")
    for h in committed["hooks"]:
        check(len(h["hook_hash"]) == 64 and
              all(c in "0123456789ABCDEF" for c in h["hook_hash"]),
              f"{h['id']}: hook_hash is 64 uppercase hex")
        check(h["evidence"] in ("VERIFIED-SOURCE", "OBSERVED"),
              f"{h['id']}: evidence class is a known value")
    check(os.path.exists(os.path.join(ROOT, "REGISTRY.md")),
          "REGISTRY.md exists at repo root")

    if failures:
        for f_ in failures:
            print("FAIL:", f_)
        print(f"{checks - len(failures)}/{checks} passed")
        return 1
    print(f"{checks}/{checks} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
