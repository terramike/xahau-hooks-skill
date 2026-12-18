#!/usr/bin/env python3
"""Generate registry.json from the CLI registry in bin/hooks_common.py.

Single source of truth: the REGISTRY data the `xahau-hooks` CLI
uses. This exporter renders it as the public, fetchable JSON
(schema xahau-known-hooks/1). Run it whenever the registry changes;
tests/test_registry_export.py fails if the committed registry.json
drifts from the CLI registry.

Usage: python3 tools/export-registry.py [--out registry.json]
"""
import argparse
import importlib.util
import json
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load_common():
    path = os.path.join(ROOT, "bin", "hooks_common.py")
    spec = importlib.util.spec_from_file_location("hooks_common", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_document(common):
    hooks = []
    for e in common.REGISTRY:
        hooks.append({
            "id": e["id"],
            "name": e["name"],
            "hook_hash": e["hook_hash"],
            "sha256": e["sha256"],
            "evidence": str(e["evidence"]),
            "source": e["source"],
            "fires_on": e["fires_on"],
            "emits": e["emits"],
            "can_reject": e["can_reject"],
            "moves_funds": e["moves_funds"],
            "summary": e["summary"],
            "notes": e["notes"],
        })
    return {
        "schema": "xahau-known-hooks/1",
        "name": "Xahau Known-Hooks Registry",
        "version": "0.1.0",
        "updated": date.today().isoformat(),
        "maintainer": "terramike/xahau-hooks-skill",
        "canonical_source": "https://github.com/terramike/xahau-hooks-skill",
        "description": (
            "Known Xahau Hooks identified by HookHash, with an evidence "
            "class that never blurs: VERIFIED-SOURCE means the published "
            "source was compiled with the documented toolchain and "
            "reproduced this hash; OBSERVED means this exact hash was "
            "seen installed on real accounts and the code was not "
            "reproduced from source. Absence from this registry means "
            "UNKNOWN, not malicious."
        ),
        "evidence_classes": {
            "VERIFIED-SOURCE": (
                "Published source compiled by the registry maintainers "
                "with the documented toolchain; resulting module "
                "SHA-512Half equals hook_hash."
            ),
            "OBSERVED": (
                "Exact hook_hash seen installed on real accounts. Code "
                "not reproduced from source; identification is by hash "
                "and reputation only."
            ),
            "UNKNOWN": (
                "Not in this registry. Not matched to published, "
                "reviewed source. Do not trust until it is."
            ),
        },
        "transaction_types": {
            "0": "Payment",
            "22": "SetHook",
            "92": "Cron",
            "95": "Remit",
            "99": "Invoke",
        },
        "hooks": hooks,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "registry.json"))
    args = ap.parse_args()
    doc = build_document(load_common())
    with open(args.out, "w") as f:
        f.write(json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n")
    print(f"wrote {args.out}: {len(doc['hooks'])} hooks")


if __name__ == "__main__":
    sys.exit(main())
