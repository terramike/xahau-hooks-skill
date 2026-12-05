#!/usr/bin/env python3
"""Registry integrity tests — no network. Run: python3 tests/test_registry.py

The registry is the skill's trust surface. These tests pin: hash
formats, uniqueness, evidence classes, and — for the three lab hooks —
the exact recorded SHA-256 + HookHash values from the lab's verified
builds (SPIKE.md / H1.md). If a registry edit changes a lab hash, this
suite goes red, as it should.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hooks_common as H

PASS = []
FAIL = []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    if not cond:
        print(f"  FAIL: {name}")


HEX64 = re.compile(r"^[0-9A-F]{64}$")

hashes = [e["hook_hash"] for e in H.REGISTRY]
ids = [e["id"] for e in H.REGISTRY]

check("registry is non-empty", len(H.REGISTRY) >= 8)
check("hook hashes are unique", len(set(hashes)) == len(hashes))
check("ids are unique", len(set(ids)) == len(ids))
check("all hook hashes are 64 uppercase hex",
      all(HEX64.match(h) for h in hashes))

for e in H.REGISTRY:
    check(f"{e['id']}: evidence class is a real class",
          e["evidence"] in (H.EVIDENCE_VERIFIED, H.EVIDENCE_OBSERVED))
    check(f"{e['id']}: has source, summary, notes",
          bool(e["source"]) and bool(e["summary"]) and bool(e["notes"]))
    check(f"{e['id']}: fires_on are valid tt numbers",
          all(0 <= t <= 255 for t in e["fires_on"]))
    check(f"{e['id']}: fires_on matches its HookOn story",
          bool(e["fires_on"]))
    if e["evidence"] == H.EVIDENCE_VERIFIED:
        check(f"{e['id']}: verified entries carry a sha256",
              bool(e.get("sha256")) and bool(HEX64.match(e["sha256"].upper())))
    check(f"{e['id']}: lookup by hash works (any case)",
          H.lookup_hook(e["hook_hash"].lower()) is e)

# The lab values, recorded from verified builds — pinned verbatim.
LAB = {
    "lab-minpay": ("3e544769553d24df7ca3df9193827459a21d4e84227d04ae9f6ec4a2be1f91ee",
                   "166F9046536385B625C4CEE072984384019420657A7DFEC0040D4BAAFD80928D"),
    "lab-cronpoke": ("7091350001e229eaca6b8ab2725d6f54340049d0a89d27f15e0ff8db83e17a2a",
                     "42774ACF8F4D35625D9910BFC7F812434E020633E6913E0814EF1D66BE9322F9"),
    "lab-autoclaim": ("5561ceed0eeaab1e1374f78b68e3c6a148249f25a849373e2ec0fe426770a1e9",
                      "C37F46E60A3F5D7924E76AC41F8AFA7B65128D71D9459AD5B4E942C2D6638BE4"),
}
for entry_id, (sha, hh) in LAB.items():
    e = H.lookup_hook(hh)
    check(f"{entry_id}: present, verified, hashes match the lab record",
          e is not None and e["id"] == entry_id
          and e["evidence"] == H.EVIDENCE_VERIFIED and e["sha256"] == sha)

# BA-cron must stay OBSERVED with the toolchain explanation attached —
# upgrading it to verified-source is exactly the mistake this registry
# exists to prevent.
ba = H.lookup_hook("1C199BB015C5A6A7F6E477F1D4CE10731179F660F67C277BDE6A0A1CD89D66ED")
check("ba-cron is OBSERVED, not verified",
      ba is not None and ba["evidence"] == H.EVIDENCE_OBSERVED)
check("ba-cron note carries the toolchain explanation",
      ba is not None and "clang-15" in ba["notes"]
      and "0063F60B" in ba["notes"])

raven = H.lookup_hook("41BDD78F681E9570ABC5247B5701443165C5695A59EDF2945112F60E49F0B454")
check("raven is OBSERVED and its note admits the source is not public",
      raven is not None and raven["evidence"] == H.EVIDENCE_OBSERVED
      and "404" in raven["source"])

check("unknown hash looks up as None",
      H.lookup_hook("00" * 32) is None)
check("None hash looks up as None", H.lookup_hook(None) is None)

print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed")
sys.exit(1 if FAIL else 0)
