#!/usr/bin/env python3
"""Inspect/verify/explain rendering tests — no network.
Run: python3 tests/test_inspect_explain.py

Feeds the RECORDED live reads (tests/fixtures/*.json — real
account_objects + account_info + HookDefinition entries captured from
testnet and mainnet on 2026-12-05) through the same assembly +
rendering code the CLI uses live, and pins the identifications:
the lab accounts must identify as their lab hooks, the One Xahau RVN
pool must identify all four of its hooks as OBSERVED.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

BIN = os.path.join(os.path.dirname(__file__), "..", "bin")
sys.path.insert(0, BIN)
import hooks_common as H

from importlib.machinery import SourceFileLoader
_loader = SourceFileLoader("xahau_hooks_cli", os.path.join(BIN, "xahau-hooks"))
spec = importlib.util.spec_from_loader("xahau_hooks_cli", _loader)
CLI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CLI)

FIX = Path(__file__).parent / "fixtures"
PASS = []
FAIL = []


def check(name, cond):
    (PASS if cond else FAIL).append(name)
    if not cond:
        print(f"  FAIL: {name}")


def load(name):
    return json.loads((FIX / name).read_text())


def collected_for(account_fixture, definition_files):
    fx = load(account_fixture)
    raw = H.installs_from_objects(fx["account_objects"]["account_objects"])
    definitions = {}
    for df in definition_files:
        d = load(df)
        definitions[d["hook_hash"]] = d["ledger_entry"]
    return H.assemble_collected(fx["account"], fx["network"],
                                fx["account_info"], raw, definitions)


# ---- the autoclaim account (testnet) ---------------------------------
c = collected_for("autoclaim-account.json", ["autoclaim-definition.json"])
check("autoclaim account: exactly one install", len(c["installs"]) == 1)
inst = c["installs"][0]
check("autoclaim install identified as lab-autoclaim",
      inst["registry"] is not None and inst["registry"]["id"] == "lab-autoclaim")
check("autoclaim account: asfTshCollect detected (Flags 33554432)",
      c["tsh_collect"] is True)
check("autoclaim account: namespace + state count surfaced",
      c["hook_namespaces"] == ["8DE24B055B0032114B5C74544CC626FFE2DE431EBB8A649E96D2208B5E41F7D0"]
      and c["hook_state_count"] == 1)
text = CLI.render_inspect(c)
check("inspect renders the identification + evidence class",
      "lab-autoclaim" in text and "VERIFIED-SOURCE" in text)
check("inspect renders decoded triggers incl. Cron",
      "fires on: SetHook, Cron, Invoke" in text)
check("inspect renders hsfCOLLECT from the definition flags",
      "hsfCOLLECT" in text)
vtext = CLI.render_verify(c)
check("verify renders VERIFIED-SOURCE with its source",
      "VERIFIED-SOURCE" in vtext and "examples/lab-hooks/autoclaim.c" in vtext)
etext = CLI.render_explain_account(c)
check("explain names the ClaimReward emit + the fail-closed gate",
      "ClaimReward" in etext and "fail-closed" in etext.lower())
check("explain states the evidence class in plain words",
      "the code on-chain is the code you can read" in etext)

# ---- minpay + cronpoke accounts (testnet) -----------------------------
c = collected_for("minpay-account.json", ["minpay-definition.json"])
check("minpay account identified; no tshCollect (Flags 0)",
      c["installs"][0]["registry"]["id"] == "lab-minpay"
      and c["tsh_collect"] is False)
check("minpay inspect decodes Payment-only",
      "fires on: Payment" in CLI.render_inspect(c))

c = collected_for("cronpoke-account.json", ["cronpoke-definition.json"])
check("cronpoke account identified; tshCollect on",
      c["installs"][0]["registry"]["id"] == "lab-cronpoke"
      and c["tsh_collect"] is True)

# ---- the One Xahau XAH/RVN pool (mainnet) ------------------------------
c = collected_for("rvn-pool-account.json",
                  ["rvn-amm-v1-definition.json", "ba-cron-definition.json",
                   "raven-definition.json", "escape-hatch-definition.json"])
check("RVN pool: four installs", len(c["installs"]) == 4)
by_slot = {i["slot"]: i for i in c["installs"]}
check("RVN slot 0 is the original AMM build",
      by_slot[0]["registry"]["id"] == "onexah-amm-v1")
check("RVN slot 1 is Raven",
      by_slot[1]["registry"]["id"] == "odinseye-raven")
check("RVN slot 2 is BA-cron with install Flags 4 (hsfCOLLECT)",
      by_slot[2]["registry"]["id"] == "cbot-ba-cron"
      and by_slot[2]["flags"] == 4)
check("RVN slot 3 is the escape hatch",
      by_slot[3]["registry"]["id"] == "onexah-escape-hatch")
vtext = CLI.render_verify(c)
check("RVN verify: every hook OBSERVED, none upgraded to verified",
      vtext.count("OBSERVED") == 4 and "VERIFIED-SOURCE" not in vtext)
text = CLI.render_inspect(c)
check("RVN inspect decodes AMM parameters (AMM_LP_CUR)",
      "AMM_LP_CUR" in text)
check("RVN inspect decodes Raven triggers (Payment, Remit, Invoke)",
      "fires on: Payment, Remit, Invoke" in text)
etext = CLI.render_explain_account(c)
check("RVN explain keeps BA-cron honest (OBSERVED wording)",
      "NOT reproduced from source" in etext)

# ---- unknown + empty ---------------------------------------------------
lines = CLI.explain_lines_for_hook("AB" * 32, None, None)
joined = "\n".join(lines)
check("unknown hook explanation is honest, not alarmist",
      "UNKNOWN" in joined and "not the same as" in joined
      and "malicious" in joined)

empty = H.assemble_collected("rNobody", "xahau", {"account_data": {}}, [], {})
check("empty account renders the no-hooks line",
      "no hooks installed" in CLI.render_inspect(empty))
check("empty account explains plainly",
      "Nothing is watching" in CLI.render_explain_account(empty))

print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed")
sys.exit(1 if FAIL else 0)
