#!/usr/bin/env python3
"""HookOn codec tests — no network. Run: python3 tests/test_hookon.py

The HookOn bitfield is where hooks tooling goes to die: it is
active-LOW (bit set = do NOT fire) except bit 22 (SetHook), which is
active-HIGH. The H0 spike burned a submission on a hand-typed literal;
these tests pin the codec against the values the lab actually
installed on testnet (SPIKE.md / H1.md) and the definitions read back
from live HookDefinition entries.
"""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hooks_common as H

PASS = []
FAIL = []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    if not cond:
        print(f"  FAIL: {name}")


# The exact values from the lab (SPIKE.md §4, H1.md stages 1+2) and
# from live HookDefinition entries recorded 2026-12-05. The two
# constructed literals are built by digit math, not transcription —
# the spike's own 62-char hand-typed HookOn is the cautionary tale
# (SPIKE.md §5.3): digit 5 from the right is B (bit 22 = 0), the last
# digit is E (bit 0 = 0) for minpay, F for fire-on-nothing.
MINPAY_HOOKON = "F" * 58 + "BFFFFE"          # fires on Payment only
NONE_HOOKON = "F" * 58 + "BFFFFF"            # fires on nothing
CRON_HOOKON = "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF7EFFFFFFFFFFFFFFFFFFFFFFF"
BACRON_HOOKON = "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF7EFFFFFFFFFFFFFFFFFBFFFFF"

check("minpay HookOn decodes to Payment only",
      H.hookon_decode(MINPAY_HOOKON) == {0})
check("cron HookOn decodes to SetHook+Cron+Invoke",
      H.hookon_decode(CRON_HOOKON) == {22, 92, 99})
check("BA-cron live HookOn decodes to Cron+Invoke (no SetHook)",
      H.hookon_decode(BACRON_HOOKON) == {92, 99})
check("encode(Payment) reproduces the minpay literal",
      H.hookon_encode({0}) == MINPAY_HOOKON)
check("encode(SetHook,Cron,Invoke) reproduces the cron literal",
      H.hookon_encode({22, 92, 99}) == CRON_HOOKON)
check("encode(fire on nothing) is all-ones except bit 22 cleared",
      H.hookon_encode(set()) == NONE_HOOKON)
check("encode(fire on everything) is all-zero except bit 22 set",
      H.hookon_encode(set(range(256))) ==
      "0000000000000000000000000000000000000000000000000000000000400000")

import random
random.seed(42)
roundtrip_ok = True
for _ in range(200):
    s = {random.randrange(256) for _ in range(random.randrange(0, 40))}
    if H.hookon_decode(H.hookon_encode(s)) != s:
        roundtrip_ok = False
check("200 random encode/decode round-trips", roundtrip_ok)

for bad in ("FF", "Z" * 64, "FF" * 33, "", None):
    try:
        H.hookon_decode(bad)
        ok = False
    except (ValueError, TypeError):
        ok = True
    check(f"decode rejects {str(bad)[:12]!r}", ok)

try:
    H.hookon_encode({256})
    ok = False
except ValueError:
    ok = True
check("encode rejects tt 256", ok)

# tt table sanity — the values the whole skill leans on.
for num, name in ((0, "Payment"), (22, "SetHook"), (92, "Cron"),
                  (93, "CronSet"), (95, "Remit"), (98, "ClaimReward"),
                  (99, "Invoke")):
    check(f"tt {num} is {name}", H.TT_NAMES.get(num) == name
          and H.TT_BY_NAME.get(name) == num)

check("hookon_names renders names in tt order",
      H.hookon_names(CRON_HOOKON) == ["SetHook", "Cron", "Invoke"])

# HookDefinition keylet: index computed from the recorded autoclaim
# definition fixture must equal the index the live node returned.
import json
from pathlib import Path
fix = json.loads((Path(__file__).parent / "fixtures" /
                  "autoclaim-definition.json").read_text())
check("definition keylet index matches the live node",
      H.hook_definition_index(fix["hook_hash"]) ==
      "951B5532515DDEF6A4C7275757083D4AE3419E448281D2128B8CB304942B1AF6")

check("hook hash of empty bytes is SHA-512Half of empty",
      H.hook_hash_of_wasm(b"") ==
      "CF83E1357EEFB8BDF1542850D66D8007D620E4050B5715DC83F4A921D36CE9CE")

print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed")
sys.exit(1 if FAIL else 0)
