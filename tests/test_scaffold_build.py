#!/usr/bin/env python3
"""Scaffold + build tests — local only, builds in temp dirs.
Run: python3 tests/test_scaffold_build.py

Scaffolds a project into a temp dir, checks the template landed
whole, then compiles BOTH the scaffolded starter hook and the lab's
minpay.c through the CLI's build path (temp dir; the .wasm is hashed
and deleted there). Pins the minpay build to the lab's recorded
hashes — the compiler is deterministic, so source + headers +
compiler version must reproduce them byte-for-byte. Also asserts the
repo tree itself never gains a .wasm file (Mike's ruling).

If no hooks-compiler can be resolved, the build checks SKIP (the
compiler is a tools/ dependency: `cd tools && npm install`).
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BIN = os.path.join(os.path.dirname(__file__), "..", "bin")
sys.path.insert(0, BIN)
import hooks_common as H

from importlib.machinery import SourceFileLoader
_loader = SourceFileLoader("xahau_hooks_cli", os.path.join(BIN, "xahau-hooks"))
spec = importlib.util.spec_from_loader("xahau_hooks_cli", _loader)
CLI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CLI)

REPO = Path(__file__).resolve().parent.parent
PASS = []
FAIL = []
SKIP = []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    if not cond:
        print(f"  FAIL: {name}")


def skip(name, why):
    SKIP.append(name)
    print(f"  SKIP: {name} ({why})")


# ---- scaffold ---------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    proj = Path(td) / "my-hook"
    rc = CLI.main(["scaffold", str(proj)])
    check("scaffold exits 0", rc == 0)
    for rel in ("hook.c", "build.sh", "README.md",
                "include/hookapi.h", "include/macro.h",
                "include/sfcodes.h", "include/extern.h",
                "include/error.h", "include/types.h"):
        check(f"scaffold produces {rel}", (proj / rel).exists())
    src = (proj / "hook.c").read_text()
    check("scaffolded hook carries the guard pattern",
          "_g(1, 1)" in src and "accept(" in src)

# Refusal is asserted via subprocess: die() exits the process.
proc = subprocess.run(
    [sys.executable, str(Path(BIN) / "xahau-hooks"), "scaffold",
     str(REPO / "tests")],
    capture_output=True, text=True)
check("scaffold CLI refuses a non-empty dir",
      proc.returncode != 0 and "refusing" in proc.stderr)

# ---- build -------------------------------------------------------------
compiler = CLI.find_compiler()
if compiler is None:
    skip("build minpay reproduces lab hashes", "no hooks-compiler resolved")
    skip("build scaffolded starter hook", "no hooks-compiler resolved")
else:
    size, sha, hh = CLI.build_hook(
        str(REPO / "examples" / "lab-hooks" / "minpay.c"))
    check("minpay build size matches the lab record (510)",
          size == 510)
    check("minpay build sha256 matches the lab record",
          sha == "3e544769553d24df7ca3df9193827459a21d4e84227d04ae9f6ec4a2be1f91ee")
    check("minpay build HookHash matches the lab record",
          hh == "166F9046536385B625C4CEE072984384019420657A7DFEC0040D4BAAFD80928D")
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "starter"
        CLI.main(["scaffold", str(proj)])
        size2, sha2, hh2 = CLI.build_hook(str(proj / "hook.c"))
        check("scaffolded starter hook builds (sane size + hashes)",
              0 < size2 <= 65535 and len(sha2) == 64 and len(hh2) == 64)

# ---- the repo never carries a .wasm ------------------------------------
stray = [p for p in REPO.rglob("*.wasm") if "node_modules" not in p.parts]
check("no .wasm anywhere in the repo tree (outside node_modules)",
      stray == [])

print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed"
      + (f", {len(SKIP)} skipped" if SKIP else ""))
sys.exit(1 if FAIL else 0)
