"""Shared library for the Xahau Hooks Skill (xahau-hooks).

Read-only ledger access (HTTPS JSON-RPC), the HookOn bitfield codec,
the HookDefinition keylet, and the known-hooks registry.

Design rules baked in here (each one cost somebody a fee or an hour in
the hooks lab — see SKILL.md "Trap rules"):

* HookOn is a 256-bit ACTIVE-LOW bitfield (bit set = do NOT fire),
  EXCEPT bit 22 (ttSET_HOOK / SetHook) which is active-HIGH.
  Always compute it. Never transcribe a HookOn literal by hand.
* account_info does NOT render an account's hooks on current builds.
  Inspect via account_objects (the Hook ledger object) for installs,
  and the HookDefinition ledger entry for HookOn / HookNamespace /
  flags — those fields are not on the install object.
* Public-node HTTPS from some networks needs a full browser
  User-Agent and retries; a JSON-RPC `result.error` must be rejected
  explicitly, never treated as an empty result.
* Stock xrpl-py's binary codec has no Xahau transaction definitions.
  This library never encodes transactions — reads are plain JSON-RPC.
"""
import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request

__version__ = "0.1.0"

# ---------------------------------------------------------------- networks

NETWORKS = {
    "xahau": {
        "url": "https://xahau.network",
        "network_id": 21337,
        "label": "Xahau mainnet",
    },
    "xahau-testnet": {
        "url": "https://xahau-test.net",
        "network_id": 21338,
        "label": "Xahau testnet",
    },
}

DEFAULT_NETWORK = "xahau"

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64; rv:128.0) "
              "Gecko/20100101 Firefox/128.0")

# ------------------------------------------------------- transaction types
# From the network's own server_definitions snapshot (TRANSACTION_TYPES),
# cross-checked against testnet + mainnet definitions on 2026-12-05.

TT_NAMES = {
    0: "Payment", 1: "EscrowCreate", 2: "EscrowFinish", 3: "AccountSet",
    4: "EscrowCancel", 5: "SetRegularKey", 7: "OfferCreate",
    8: "OfferCancel", 10: "TicketCreate", 12: "SignerListSet",
    13: "PaymentChannelCreate", 14: "PaymentChannelFund",
    15: "PaymentChannelClaim", 16: "CheckCreate", 17: "CheckCash",
    18: "CheckCancel", 19: "DepositPreauth", 20: "TrustSet",
    21: "AccountDelete", 22: "SetHook", 25: "NFTokenMint",
    26: "NFTokenBurn", 27: "NFTokenCreateOffer", 28: "NFTokenCancelOffer",
    29: "NFTokenAcceptOffer", 30: "Clawback", 31: "AMMClawback",
    35: "AMMCreate", 36: "AMMDeposit", 37: "AMMWithdraw", 38: "AMMVote",
    39: "AMMBid", 40: "AMMDelete", 45: "URITokenMint", 46: "URITokenBurn",
    47: "URITokenBuy", 48: "URITokenCreateSellOffer",
    49: "URITokenCancelSellOffer", 50: "XChainCreateClaimID",
    51: "XChainCommit", 52: "XChainClaim",
    53: "XChainAccountCreateCommit", 54: "XChainAddClaimAttestation",
    55: "XChainAddAccountCreateAttestation", 56: "XChainModifyBridge",
    57: "XChainCreateBridge", 58: "DIDSet", 59: "DIDDelete",
    60: "OracleSet", 61: "OracleDelete", 62: "LedgerStateFix",
    63: "MPTokenIssuanceCreate", 64: "MPTokenIssuanceDestroy",
    65: "MPTokenIssuanceSet", 66: "MPTokenAuthorize",
    67: "CredentialCreate", 68: "CredentialAccept", 69: "CredentialDelete",
    70: "NFTokenModify", 71: "PermissionedDomainSet",
    72: "PermissionedDomainDelete", 89: "Entropy", 91: "SetManifest",
    92: "Cron", 93: "CronSet", 94: "SetRemarks", 95: "Remit",
    96: "GenesisMint", 97: "Import", 98: "ClaimReward", 99: "Invoke",
    100: "EnableAmendment", 101: "SetFee", 102: "UNLModify",
    103: "EmitFailure", 104: "UNLReport",
}
TT_BY_NAME = {name: num for num, name in TT_NAMES.items()}

TT_SET_HOOK = 22  # the one active-HIGH bit in HookOn

# Hook Flags (sfFlags on a Hook / HookDefinition)
HSF_OVERRIDE = 1
HSF_NS_DELETE = 2
HSF_COLLECT = 4

# AccountRoot flag bit for asfTshCollect (AccountSet SetFlag 11):
# empirically 0x02000000 on mainnet 2026.10.13 / testnet 2026.10.16 —
# both lab accounts that ran AccountSet(SetFlag 11) show Flags 33554432,
# the account that did not shows 0.
ASF_TSH_COLLECT_BIT = 0x02000000

# ------------------------------------------------------------------- RPC


class RpcError(Exception):
    pass


def rpc_call(url, method, params, retries=4, timeout=30):
    """One JSON-RPC call with browser UA + retries.

    Raises RpcError on transport failure or a JSON-RPC result.error —
    an error result is NEVER returned as if it were data.
    """
    body = json.dumps({"method": method, "params": [params]}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            result = payload.get("result")
            if not isinstance(result, dict):
                raise RpcError(f"{method}: malformed response (no result)")
            if result.get("error"):
                raise RpcError(
                    f"{method}: {result.get('error')} "
                    f"{result.get('error_message', '')}".strip())
            if result.get("status") == "error":
                raise RpcError(f"{method}: {result.get('error_message', 'error')}")
            return result
        except RpcError:
            raise
        except (urllib.error.URLError, OSError, ValueError,
                http.client.HTTPException) as exc:
            # Includes IncompleteRead: public nodes drop mid-body on
            # large responses often enough that the lab hit it on a
            # busy mainnet account. Retrying is the correct response.
            last = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RpcError(f"{method}: transport failed after {retries} tries: {last}")


class Network:
    def __init__(self, name):
        if name not in NETWORKS:
            raise RpcError(f"unknown network {name!r} "
                           f"(choose from {sorted(NETWORKS)})")
        self.name = name
        self.url = NETWORKS[name]["url"]
        self.network_id = NETWORKS[name]["network_id"]
        self.label = NETWORKS[name]["label"]

    def rpc(self, method, params, retries=4):
        return rpc_call(self.url, method, params, retries=retries)


# -------------------------------------------------------------- HookOn codec

def _check_hookon(value):
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError("HookOn must be exactly 64 hex characters")
    int(value, 16)  # raises ValueError on non-hex
    return value.upper()


def hookon_decode(hookon_hex):
    """HookOn hex -> set of transaction-type numbers the hook fires on.

    Active-low: a tt fires when its bit is 0 — except tt 22 (SetHook),
    which is active-high: it fires when its bit is 1.
    """
    v = int(_check_hookon(hookon_hex), 16)
    fires = set()
    for tt in range(256):
        bit = (v >> tt) & 1
        if tt == TT_SET_HOOK:
            if bit:
                fires.add(tt)
        elif not bit:
            fires.add(tt)
    return fires


def hookon_encode(fires):
    """Set of transaction-type numbers -> HookOn hex (computed, always)."""
    fires = {int(tt) for tt in fires}
    for tt in fires:
        if not 0 <= tt <= 255:
            raise ValueError(f"transaction type out of range: {tt}")
    v = (1 << 256) - 1  # start from "fires on nothing"
    for tt in range(256):
        if tt == TT_SET_HOOK:
            if tt in fires:
                v |= 1 << tt
            else:
                v &= ~(1 << tt)
        elif tt in fires:
            v &= ~(1 << tt)
    return "%064X" % v


def tt_name(tt):
    return TT_NAMES.get(tt, f"tt{tt}")


def hookon_names(hookon_hex):
    return [tt_name(tt) for tt in sorted(hookon_decode(hookon_hex))]


# ------------------------------------------------------- HookDefinition key

# Ledger-entry keylet space for HookDefinition: the index is
# SHA-512Half( uint16be(0x44) || HookHash ). Verified live on testnet +
# mainnet 2026-12-05; the `ledger_entry` {"hook_definition": ...}
# selector resolves to the same index.
HOOK_DEFINITION_SPACE = 0x44


def hook_definition_index(hook_hash):
    h = bytes.fromhex(hook_hash)
    if len(h) != 32:
        raise ValueError("HookHash must be 32 bytes (64 hex chars)")
    preimage = HOOK_DEFINITION_SPACE.to_bytes(2, "big") + h
    return hashlib.sha512(preimage).digest()[:32].hex().upper()


def hook_hash_of_wasm(wasm_bytes):
    """The on-ledger HookHash of a compiled module: SHA-512Half."""
    return hashlib.sha512(wasm_bytes).digest()[:32].hex().upper()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------- ledger reads

def fetch_account_info(net, account):
    return net.rpc("account_info", {"account": account,
                                    "ledger_index": "validated"})


def installs_from_objects(objects):
    """Extract Hook installs from an account_objects object list.

    Pure function (no network) — the live fetcher below and the test
    suite both run through here. Slots with no HookHash (empty slots,
    which some builds render) are skipped.
    """
    installs = []
    for obj in objects or []:
        if obj.get("LedgerEntryType") != "Hook":
            continue
        for slot, entry in enumerate(obj.get("Hooks", [])):
            hook = entry.get("Hook", {}) if isinstance(entry, dict) else {}
            if not hook.get("HookHash"):
                continue
            installs.append({
                "slot": slot,
                "hook_hash": hook["HookHash"].upper(),
                "flags": hook.get("Flags"),
                "parameters": hook.get("HookParameters"),
            })
    installs.sort(key=lambda h: h["slot"])
    return installs


def fetch_hook_installs(net, account):
    """All Hook installs on an account, via account_objects pagination.

    Asks the node for type="hook" first (busy accounts have huge
    object lists; the filtered response is a fraction of the size).
    If the node rejects the filter, falls back to an unfiltered scan —
    installs_from_objects filters client-side either way.
    """
    try:
        return _fetch_installs(net, account, filtered=True)
    except RpcError:
        return _fetch_installs(net, account, filtered=False)


def _fetch_installs(net, account, filtered):
    installs = []
    marker = None
    while True:
        params = {"account": account, "ledger_index": "validated",
                  "limit": 200}
        if filtered:
            params["type"] = "hook"
        if marker:
            params["marker"] = marker
        result = net.rpc("account_objects", params)
        installs.extend(installs_from_objects(result.get("account_objects")))
        marker = result.get("marker")
        if not marker:
            break
    installs.sort(key=lambda h: h["slot"])
    return installs


def fetch_hook_definition(net, hook_hash):
    """The HookDefinition ledger entry for a hash, or None if absent.

    Definitions can be large (CreateCode up to ~64 KB, doubled as
    hex) and public nodes truncate big responses on this network
    path often enough that this fetch gets extra retries.
    """
    try:
        result = net.rpc("ledger_entry",
                         {"hook_definition": hook_hash,
                          "ledger_index": "validated"}, retries=7)
        return result.get("node")
    except RpcError as exc:
        if "entryNotFound" not in str(exc) and "not found" not in str(exc):
            raise
    # Fallback: the computed keylet index (same entry, addressed raw).
    try:
        result = net.rpc("ledger_entry",
                         {"index": hook_definition_index(hook_hash),
                          "ledger_index": "validated"}, retries=7)
        return result.get("node")
    except RpcError as exc:
        if "entryNotFound" in str(exc) or "not found" in str(exc):
            return None
        raise


# ------------------------------------------------------------ data assembly

def decode_parameters(parameters):
    """HookParameters -> [{name, name_ascii, value}] with ASCII hints."""
    out = []
    for entry in parameters or []:
        param = entry.get("HookParameter", {}) if isinstance(entry, dict) else {}
        name_hex = param.get("HookParameterName", "")
        value = param.get("HookParameterValue", "")
        out.append({
            "name": name_hex,
            "name_ascii": _hex_ascii(name_hex),
            "value": value,
            "value_ascii": _hex_ascii(value),
        })
    return out


def _hex_ascii(hexstr):
    try:
        raw = bytes.fromhex(hexstr or "")
    except ValueError:
        return None
    if raw and all(32 <= b < 127 for b in raw):
        return raw.decode("ascii")
    return None


def flag_names(flags):
    names = []
    if flags is None:
        return names
    if flags & HSF_OVERRIDE:
        names.append("hsfOVERRIDE")
    if flags & HSF_NS_DELETE:
        names.append("hsfNSDELETE")
    if flags & HSF_COLLECT:
        names.append("hsfCOLLECT")
    return names


def assemble_collected(account, network_name, info_result, installs_raw,
                       definitions):
    """Join raw reads into the collected structure the CLI renders.

    Pure function: `definitions` maps hook_hash -> HookDefinition node
    (or None). The live path (collect_account) and the fixture tests
    both assemble through here.
    """
    data = (info_result or {}).get("account_data", {})
    installs = []
    for inst in installs_raw:
        definition = definitions.get(inst["hook_hash"])
        installs.append({
            **inst,
            "parameters_decoded": decode_parameters(
                inst["parameters"]
                or (definition or {}).get("HookParameters")),
            "definition": definition,
            "registry": lookup_hook(inst["hook_hash"]),
        })
    return {
        "account": account,
        "network": network_name,
        "account_flags": data.get("Flags", 0),
        "tsh_collect": bool(data.get("Flags", 0) & ASF_TSH_COLLECT_BIT),
        "hook_namespaces": data.get("HookNamespaces", []),
        "hook_state_count": data.get("HookStateCount"),
        "installs": installs,
    }


def collect_account(net, account):
    """Full picture of an account's hooks from live reads.

    A definition that cannot be fetched (transport trouble on a large
    entry) degrades to definition=None plus a recorded warning — the
    install and its registry identification still render. Absence of
    an entry (entryNotFound) is NOT an error and records no warning.
    """
    info = fetch_account_info(net, account)
    raw = fetch_hook_installs(net, account)
    definitions = {}
    warnings = {}
    for inst in raw:
        try:
            definitions[inst["hook_hash"]] = fetch_hook_definition(
                net, inst["hook_hash"])
        except RpcError as exc:
            definitions[inst["hook_hash"]] = None
            warnings[inst["hook_hash"]] = str(exc)
    collected = assemble_collected(account, net.name, info, raw, definitions)
    collected["definition_warnings"] = warnings
    return collected


# ---------------------------------------------------------------- registry
#
# Evidence classes — the registry never blurs them:
#
# VERIFIED-SOURCE: we compiled the published source ourselves with the
#   documented toolchain and the resulting module's SHA-512Half equals
#   this hash. The code on-chain is the code you can read.
# OBSERVED: this exact hash was seen installed on real accounts. The
#   code was NOT reproduced from source. Identification is by hash and
#   reputation, not by verified code.
#
# A hook that is in neither class is UNKNOWN — which is not the same as
# malicious. It means: do not trust it until its hash is matched to
# published, reviewed source.

EVIDENCE_VERIFIED = "VERIFIED-SOURCE"
EVIDENCE_OBSERVED = "OBSERVED"

REGISTRY = [
    {
        "id": "lab-minpay",
        "name": "MinPay — minimum-payment filter (hooks lab H0)",
        "hook_hash": "166F9046536385B625C4CEE072984384019420657A7DFEC0040D4BAAFD80928D",
        "sha256": "3e544769553d24df7ca3df9193827459a21d4e84227d04ae9f6ec4a2be1f91ee",
        "evidence": EVIDENCE_VERIFIED,
        "source": "examples/lab-hooks/minpay.c (this repo); built and "
                  "testnet-proven in the Alfred hooks lab (H0 spike).",
        "fires_on": [0],
        "emits": "Nothing — it never emits transactions.",
        "can_reject": True,
        "moves_funds": "No. It can only accept or roll back payments "
                       "sent TO the account it is installed on.",
        "summary": "A teaching hook: payments of native XAH below "
                   "1 XAH are refused; everything else passes.",
        "notes": "Native XAH only — IOU payments pass unchecked. "
                 "510-byte module; HookOn fires on Payment only.",
    },
    {
        "id": "lab-cronpoke",
        "name": "CronPoke — Cron trigger proof (hooks lab H1)",
        "hook_hash": "42774ACF8F4D35625D9910BFC7F812434E020633E6913E0814EF1D66BE9322F9",
        "sha256": "7091350001e229eaca6b8ab2725d6f54340049d0a89d27f15e0ff8db83e17a2a",
        "evidence": EVIDENCE_VERIFIED,
        "source": "examples/lab-hooks/cronpoke.c (this repo); built and "
                  "testnet-proven in the Alfred hooks lab (H1 stage 1).",
        "fires_on": [22, 92, 99],
        "emits": "Nothing — it never emits transactions.",
        "can_reject": False,
        "moves_funds": "No. It accepts every trigger and does nothing "
                       "else; it exists to prove Cron firing.",
        "summary": "A proof hook that simply accepts, with a distinct "
                   "return string per trigger, so a Cron tick leaves "
                   "visible evidence in transaction metadata.",
        "notes": "181-byte module. Installed with hsfCOLLECT on an "
                 "asfTshCollect account; fired twice on a 60-second "
                 "CronSet schedule with no incoming payment.",
    },
    {
        "id": "lab-autoclaim",
        "name": "AutoClaim — fail-closed reward auto-claim (hooks lab H1)",
        "hook_hash": "C37F46E60A3F5D7924E76AC41F8AFA7B65128D71D9459AD5B4E942C2D6638BE4",
        "sha256": "5561ceed0eeaab1e1374f78b68e3c6a148249f25a849373e2ec0fe426770a1e9",
        "evidence": EVIDENCE_VERIFIED,
        "source": "examples/lab-hooks/autoclaim.c (this repo); built "
                  "and testnet-proven end-to-end in the Alfred hooks "
                  "lab (H1 stage 2).",
        "fires_on": [22, 92, 99],
        "emits": "ClaimReward only — a fixed transaction template "
                 "naming its own account and the Xahau genesis "
                 "account as Issuer. No other emit path exists.",
        "can_reject": False,
        "moves_funds": "It cannot send funds anywhere. The ClaimReward "
                       "it emits credits the account's own balance "
                       "reward, minus the emitted transaction's fee.",
        "summary": "Claims the account's Xahau balance reward "
                   "automatically on a Cron schedule — but only when "
                   "the reward is actually due.",
        "notes": "Fail-closed eligibility gate: reads the account's "
                 "own RewardTime in-hook and tracks its last emit in "
                 "hook state; emits only when now >= max(RewardTime, "
                 "last emit) + 2,599,980 s. Three testnet Cron ticks "
                 "produced exactly one ClaimReward (tesSUCCESS) and "
                 "zero burned fees. 1,642-byte module.",
    },
    {
        "id": "cbot-ba-cron",
        "name": "BA-cron — Balance Reward auto-claim (Cbot Labs)",
        "hook_hash": "1C199BB015C5A6A7F6E477F1D4CE10731179F660F67C277BDE6A0A1CD89D66ED",
        "sha256": None,
        "evidence": EVIDENCE_OBSERVED,
        "source": "Published source: github.com/Cbot-XRPL/cbot-labs-hooks "
                  "(basic/ba-cron). This hash is the repo-bundled "
                  "module's hash, observed installed on all three One "
                  "Xahau AMM pool accounts (install Flags 4 = "
                  "hsfCOLLECT).",
        "fires_on": [92, 99],
        "emits": "ClaimReward for the account it is installed on "
                 "(per its published source and documentation).",
        "can_reject": False,
        "moves_funds": "Per its published source, no: its only emit is "
                       "the account's own ClaimReward.",
        "summary": "The ecosystem's standard reward auto-claimer: on "
                   "a Cron schedule it claims the account's Xahau "
                   "balance reward so the owner never has to.",
        "notes": "NOT verified-source, and the reason matters: "
                 "compiling the published C source with the current "
                 "hooks-compiler (Clang 22) produces a DIFFERENT hash "
                 "(0063F60B…, recorded in lab research). Cbot's "
                 "BUILDING-HOOKS.md explains the live module was built "
                 "with the retired clang-15 buildbox toolchain, which "
                 "current tooling cannot reproduce byte-for-byte. The "
                 "live definition's HookOn decodes to Cron + Invoke "
                 "(no SetHook trigger on this build).",
    },
    {
        "id": "odinseye-raven",
        "name": "Odin's Eye Raven — account guard (Cbot Labs)",
        "hook_hash": "41BDD78F681E9570ABC5247B5701443165C5695A59EDF2945112F60E49F0B454",
        "sha256": None,
        "evidence": EVIDENCE_OBSERVED,
        "source": "Source NOT public: github.com/Cbot-XRPL/odinseyes "
                  "returns 404 (checked 2026-12-05). Hash observed "
                  "installed on all three One Xahau AMM pool accounts.",
        "fires_on": [0, 95, 99],
        "emits": "None known.",
        "can_reject": True,
        "moves_funds": "Described as a guard: it screens transactions "
                       "against the Odin's Eye registry and can reject "
                       "flagged counterparties. This description comes "
                       "from the One Xahau Hooks Toolkit listing and "
                       "is NOT verified from source — the source is "
                       "not public.",
        "summary": "A security guard hook for accounts: it watches "
                   "payments and remits and can turn away counterparties "
                   "flagged by the Odin's Eye registry.",
        "notes": "Identification is by hash + the toolkit listing "
                 "only. The live definition carries 8 hook parameters. "
                 "Treat capability claims as unverified until source "
                 "is published and reproduced.",
    },
    {
        "id": "onexah-amm-v1",
        "name": "One Xahau AMM pool hook — original build",
        "hook_hash": "834741D6864C005D03AA82CCA6ECABA133B9016688E71A02E4A443707367A0E3",
        "sha256": None,
        "evidence": EVIDENCE_OBSERVED,
        "source": "Observed on mainnet 2026-12-05 at slot 0 of the "
                  "XAH/RVN pool account "
                  "rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT (One Xahau). "
                  "Source not reproduced.",
        "fires_on": [0, 95, 99],
        "emits": "AMM pool transactions (swaps/liquidity) as part of "
                 "the One Xahau protocol — per protocol documentation, "
                 "not verified from source.",
        "can_reject": True,
        "moves_funds": "It IS the pool: the account's funds move only "
                       "through this hook's AMM logic. The pool account "
                       "is blackholed (keys disabled), so the hook is "
                       "the only thing that can move them.",
        "summary": "The automated-market-maker hook running the "
                   "XAH/RVN pool: swappers trade against the pool "
                   "account and the hook does the accounting.",
        "notes": "57,623-byte module (CreateCode). Parameters include "
                 "AMM_LP_CUR, CUR, DAO_BPS, FEECY, ISSUER. Superseded "
                 "on the other pools by the patched build "
                 "(onexah-amm-v2).",
    },
    {
        "id": "onexah-amm-v2",
        "name": "One Xahau AMM pool hook — security-patched build",
        "hook_hash": "9513A84D9D3F5EF3276E9BEDC3E0EB112600F4AC7517FAFCAFFA8A989FB29D3A",
        "sha256": None,
        "evidence": EVIDENCE_OBSERVED,
        "source": "Observed on mainnet 2026-12-05 at slot 0 of the "
                  "XAH/XXX pool rLPXFdgvriFHXt7WYybqJSu49Ff5DRzq1u and "
                  "the XAH/EVR pool "
                  "rAMMznwkgL1BB6o4eYWufMAdy6t1LPgnf (One Xahau). "
                  "Source not reproduced.",
        "fires_on": [0, 95, 99],
        "emits": "AMM pool transactions as part of the One Xahau "
                 "protocol — per protocol documentation, not verified "
                 "from source.",
        "can_reject": True,
        "moves_funds": "It IS the pool: the account's funds move only "
                       "through this hook's AMM logic on blackholed "
                       "pool accounts.",
        "summary": "The current AMM hook build running the XAH/XXX "
                   "and XAH/EVR pools.",
        "notes": "57,711-byte module. Shares its HookNamespace with "
                 "the original build (same state layout lineage). "
                 "Identified as the security-patched build per Cbot's "
                 "worked example in the One Xahau documentation.",
    },
    {
        "id": "onexah-escape-hatch",
        "name": "One Xahau escape-hatch hook",
        "hook_hash": "9412F4761288A46A9FE963E8BD9B459F267B2629217FAAFCFFA71C3EB7717828",
        "sha256": None,
        "evidence": EVIDENCE_OBSERVED,
        "source": "Observed on mainnet 2026-12-05 on all three One "
                  "Xahau AMM pool accounts. Source not reproduced.",
        "fires_on": [22, 99],
        "emits": "None known.",
        "can_reject": False,
        "moves_funds": "Unknown from public material; it fires only "
                       "on SetHook and Invoke, never on payments, so "
                       "it cannot intercept ordinary transfers.",
        "summary": "A small hook riding along on every One Xahau "
                   "pool, reachable only by an explicit Invoke — the "
                   "protocol's escape hatch.",
        "notes": "2,671-byte module, 4 hook parameters. Present "
                 "alongside the AMM, BA-cron, and Raven hooks on all "
                 "three pools.",
    },
]

_REGISTRY_BY_HASH = {e["hook_hash"]: e for e in REGISTRY}


def lookup_hook(hook_hash):
    if not hook_hash:
        return None
    return _REGISTRY_BY_HASH.get(hook_hash.upper())
