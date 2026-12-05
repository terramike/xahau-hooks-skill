#!/usr/bin/env python3
"""Install-tool refusal tests — no network, no keys.
Run: python3 tests/test_install_refusal.py

tools/install-testnet.js is the one dangerous-adjacent tool in this
skill: it signs SetHook transactions. Its safety property is that it
refuses every network except Xahau testnet BEFORE loading its
signing library, reading any key, or making any network call. These
tests run it with bogus wasm/key paths: if the refusal did not fire
first, the tool would die later with a file error instead — so the
REFUSED message + exit 3 + speed together prove the guard order.
Static checks pin the guard's position in the source.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "tools" / "install-testnet.js"
PASS = []
FAIL = []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    if not cond:
        print(f"  FAIL: {name}")


def run_tool(extra_args):
    start = time.time()
    proc = subprocess.run(
        ["node", str(TOOL), "--wasm", "/nonexistent.wasm",
         "--key-file", "/nonexistent-keys.json",
         "--namespace-string", "test"] + extra_args,
        capture_output=True, text=True, timeout=30)
    return proc, time.time() - start


for network in ("xahau", "mainnet", "xrpl", "xahau-mainnet"):
    proc, elapsed = run_tool(["--network", network])
    check(f"--network {network}: refused with exit 3",
          proc.returncode == 3)
    check(f"--network {network}: REFUSED message, no file error first",
          "REFUSED" in proc.stderr and "ENOENT" not in proc.stderr)
    check(f"--network {network}: refusal is immediate (<10s, no network)",
          elapsed < 10)

proc, _ = run_tool(["--network", "xahau-testnet",
                    "--rpc", "https://xahau.network"])
check("foreign RPC endpoint on testnet name: refused",
      proc.returncode == 3 and "REFUSED" in proc.stderr)

proc, _ = run_tool(["--network", "xahau-testnet"])
check("testnet itself passes the guard (fails later on missing wasm)",
      proc.returncode != 3 and "REFUSED" not in proc.stderr)

# Static: the guard must precede the library load and the key read.
src = TOOL.read_text()
guard_at = src.index("process.exit(3)")
require_at = src.index("require('xahau')")
keyread_at = src.index("readSeed")
check("source: refusal precedes require('xahau')", guard_at < require_at)
check("source: refusal precedes any key-file read", guard_at < keyread_at)
check("source: NetworkID 21338 is the pinned constant",
      "21338" in src and "TESTNET_NETWORK_ID = 21338" in src)
check("source: no mainnet RPC URL anywhere",
      "https://xahau.network" not in src)

print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed")
sys.exit(1 if FAIL else 0)
