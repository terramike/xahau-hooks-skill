---
name: xahau-hooks
description: Understand, inspect, verify, explain and build Xahau Hooks — with an evidence-classed registry of known hooks and a testnet-only install path. No mainnet installs, no mainnet keys, ever.
---

# Xahau Hooks Skill v0.1.0

*Companion to the Xahau Agent Skill (`xahau-agent-skill`). That skill
moves value under a propose → phone-tap boundary and deliberately
contains no SetHook. This companion is the developer + inspector side:
it teaches the hook model, reads hooks off the ledger, verifies them
against published source, and builds new ones. The two skills share
one rule — an agent never gets to install a hook on a user's mainnet
account.*

## The safety model (read this first)

- **No mainnet installs. Ever.** Nothing in this skill can submit a
  SetHook to mainnet, and no tool here will hold a mainnet key.
  `tools/install-testnet.js` hard-refuses every network except
  Xahau testnet (NetworkID 21338) *in code, before it loads its
  signing library* — and a test proves the refusal order.
- **Reads are read-only.** `inspect`, `verify`, and `explain` work
  on mainnet and testnet over plain HTTPS JSON-RPC. They sign
  nothing and submit nothing.
- **Hash-verify before trusting any hook.** A hook is identified by
  its HookHash (SHA-512Half of the module). Trust comes from
  matching that hash to published source you (or this skill's
  registry) compiled and reproduced — never from a name, a listing,
  or a screenshot.
- **Testnet keys are throwaway by design.** Testnet installs sign
  locally with testnet-only seeds. A testnet seed is worthless on
  mainnet, which is exactly why this tool is allowed to exist.

## The hook model

A **hook** is a small WebAssembly program installed on ONE account
via a `SetHook` transaction. It is not a contract deployed to a
shared address — it lives on the account and runs when transactions
touch that account.

- The account can hold up to **10 hooks** (slots 0–9). They run in
  slot order, on the way in and (for strong stakeholders) on the
  way out.
- A hook ends every execution with **accept** (the transaction
  proceeds; the hook may have written state or emitted
  transactions) or **rollback** (the transaction is rejected —
  `tecHOOK_REJECTED` — and the hook's changes are discarded, but
  the fee is still burned).
- Hooks see the **originating transaction** (`otxn_type`,
  `otxn_field`), their own account (`hook_account`), ledger state
  through slots (`slot_set` / `slot_subfield`), and their own
  persistent **hook state** (`state` / `state_set`), keyed by up to
  32-byte keys inside the hook's **HookNamespace** — a 32-byte value
  chosen at install that namespaces the state so different hooks
  (and different installs of the same hook) don't collide.
- **HookParameters** are per-install key/value pairs set in the
  SetHook. Same code, different parameters = different behaviour
  (the One Xahau AMM hooks are parameterised this way). Parameters
  are part of what you are trusting — inspect shows them.

### Stakeholders, weak and strong

A hook fires for transactions where its account is a **stakeholder**.
As the transaction's sender or receiver the account is a *strong*
stakeholder and its hooks run in the primary pass and may **emit**
transactions. In weaker positions (e.g. the owner named on a Cron
pseudo-transaction) hooks run in the **collect pass** — which is
gated, see Cron below.

### Emitted transactions

A hook can emit new transactions (`emit`), which enter the ledger
after the originating transaction. Emits are real transactions with
real fees, paid by the hook account, reserved up-front
(`etxn_reserve`). Two consequences:

1. **An emitted transaction can fail on its own.** The canonical
   case is ClaimReward: the genesis reward hook rejects a premature
   claim with `tecHOOK_REJECTED` — and the emitted fee is burned
   anyway. This skill's lab paid that tuition on mainnet in
   September 2025 ("you must wait 2,052,201 seconds").
2. Therefore: **gate before you emit, and fail closed.** The
   reference pattern is `examples/lab-hooks/autoclaim.c`: read the
   account's own `RewardTime` in-hook (via the slot pattern against
   its own AccountRoot), track the last emit in hook state, and emit
   only when `now >= max(RewardTime, last emit) + 2,599,980`. Where
   BA-cron's gate is fail-open (a failed read falls through to an
   emit), ours is fail-closed — the gate can only ever *delay* a
   claim, never cause a premature one.

### Execution budgets and module rules

Enforced by the ledger's preflight validator:

- Exports: exactly `hook` (required) and optionally `cbak`, each
  `(i32) -> i64`. `cbak` runs when an emitted transaction settles.
- Every control-flow loop must be guarded with the `_g(id, max)`
  macro; the body itself starts with `_g(1, 1)`. Unguarded modules
  are rejected.
- Max module size **65,535 bytes**; no custom sections; no floating
  point; execution is metered — a hook that runs too long fails.
- `HookApiVersion` on create must be `0`.
- A SetHook create fee scales with module size; budget for it.

## HookOn — the field that bites

`HookOn` decides which transaction types fire the hook. It is a
256-bit **active-LOW** bitfield: bit *tt* **set** means "do NOT fire
on transaction type *tt*" — **except bit 22 (SetHook), which is
active-HIGH**: the hook fires on SetHook only when bit 22 is **set**.

Rules that follow, all learned the hard way:

- **Always compute HookOn from the bit rule. Never transcribe a
  literal.** The lab's first hand-typed HookOn was 62 characters
  (rejected by validation), and a docs page's crawled example
  measured 66. This skill's codec (`hookon_encode`/`hookon_decode`)
  is pinned by tests against the exact values installed on testnet
  and read back from live HookDefinitions.
- Firing on nothing = all bits 1 with bit 22 cleared.
- The live BA-cron build fires on **Cron + Invoke only** (its
  definition's HookOn decodes so) — not on SetHook, whatever its
  source's install script suggests. Decode the definition, don't
  trust the README.

## Cron mechanics

Cron is how a hook acts without being touched:

- A **`CronSet`** transaction (tt 93) creates a `Cron` ledger object
  on the account: `StartTime` (Ripple Epoch; 0 = immediate),
  `RepeatCount` (1–256 per CronSet, extendable by another CronSet),
  `DelaySeconds` between ticks (max 31,536,000).
- When a tick is due, the engine inserts a **Cron pseudo-transaction**
  (tt 92): Account = account zero, Fee "0", `Owner` = the hook
  account.
- The tick executes a hook only when **all three** line up: the hook
  is installed with **hsfCOLLECT** (Hook Flags = 4), the account has
  **asfTshCollect** (AccountSet SetFlag 11), and the hook's HookOn
  admits tt 92. The owner is only a *weak* stakeholder on the
  pseudo-transaction, so without the collect flags the Cron tx still
  appears — with **zero HookExecutions** in its metadata. That empty
  array is the diagnostic tell.
- **The Cron object re-arms itself**: it persists, decrementing
  RepeatCount and advancing StartTime. A hook does NOT emit anything
  to keep the schedule alive. Production pattern: DelaySeconds ≈ the
  claim delay (2,599,980 s), RepeatCount 256 ≈ 21 years of monthly
  ticks, extended before exhaustion.
- Proven end-to-end on testnet in the lab (H1): ticks fired exactly
  on schedule with no incoming payment; see
  `examples/lab-hooks/cronpoke.c`.

## Inspecting hooks — where things actually live

Current node builds (mainnet 2026.10.13 / testnet 2026.10.16) split
the facts across three places. Getting this wrong is how you end up
reporting "no hooks" on a hooked account:

- **`account_info`** carries NO hook list. It does carry
  `HookNamespaces`, `HookStateCount`, and the account Flags — the
  asfTshCollect bit is empirically `0x02000000` (both lab accounts
  that ran AccountSet SetFlag 11 show Flags = 33554432; the one that
  didn't shows 0).
- **`account_objects`** carries the `Hook` ledger object: per slot,
  `HookHash`, and — build permitting — install `Flags` and
  `HookParameters`. (The testnet build renders only the hash on the
  install object; the mainnet build renders all three. Code for
  both.) Some builds also render empty slots — entries with no
  HookHash are not hooks.
- **`ledger_entry` (HookDefinition)** carries what the install
  object doesn't: `HookOn`, `HookNamespace`, definition `Flags`,
  `HookApiVersion`, `CreateCode`, `HookSetTxnID`. Fetch it with the
  `{"hook_definition": "<HookHash>"}` selector, or by index:
  SHA-512Half of `uint16be(0x44) || HookHash`. Definitions can be
  ~115 KB as hex (a 57 KB module) and public nodes truncate large
  responses on some network paths — retry, and degrade gracefully:
  an install whose definition won't load still identifies against
  the registry.

Also: busy accounts have huge object lists. Ask the node for
`type: "hook"` and filter client-side anyway.

## The registry and evidence classes

`xahau-hooks registry` lists the known hooks. Every entry carries
an **evidence class**, and the classes are never blurred:

- **VERIFIED-SOURCE** — the published source was compiled with the
  documented toolchain (hooks-compiler) and the result's
  SHA-512Half equals the on-ledger hash. The code on-chain is the
  code you can read. (All three lab hooks; their sources ship in
  `examples/lab-hooks/` and the test suite pins their hashes.)
- **OBSERVED** — the exact hash was seen installed on real
  accounts, but the code was NOT reproduced from source.
  Identification is by hash and reputation.
- **UNKNOWN** — not in the registry. Unknown ≠ malicious; most
  hooks are unknown. It means: do not trust it until its hash is
  matched to published, reviewed source.

Case study in why the classes matter — **BA-cron**: its source is
public and compiles deterministically with hooks-compiler
(Clang 22), but to a *different* hash than the live module. Cbot's
own BUILDING-HOOKS.md explains why: the live module was built with
the retired clang-15 buildbox, whose output current tooling cannot
reproduce byte-for-byte. So BA-cron is OBSERVED with the full
explanation attached — promoting it to VERIFIED-SOURCE would be
exactly the kind of quiet upgrade this registry exists to prevent.
Odin's Eye Raven is OBSERVED for a simpler reason: its source repo
returns 404. The code is not public; the registry says so.

## Building hooks

Toolchain (verified in the lab): **hooks-compiler** (npm, v0.2.0) —
one command running Clang 22 (wasm32/MVP) → wasm-ld → binaryen
wasm-opt → hook-cleaner, all as WASM inside Node (≥ 20.12). No
system clang needed.

- Headers are NOT bundled with the compiler. The canonical set is
  xahaud's `hook/genesis/headers` (`hookapi.h`, `macro.h`,
  `sfcodes.h`, `extern.h`, `error.h`, `types.h`), bundled in
  `templates/hook-project/include/` — the exact headers the lab
  builds were verified against.
- Builds are **deterministic**: same source + headers + compiler
  version + `-Oz` ⇒ identical bytes, identical HookHash. The test
  suite proves it by reproducing the lab minpay module's recorded
  SHA-256 and HookHash from source.
- `xahau-hooks build <source.c>` compiles in a **temp directory**
  and prints size + SHA-256 + HookHash. The .wasm is deleted with
  the temp dir. **No .wasm file is ever written into this repo**
  (Mike's ruling, 2026-12-04) — hooks are distributed as source +
  hashes; `*.wasm` is gitignored as a backstop.
- `xahau-hooks scaffold <dir>` starts a project from
  `templates/hook-project/` (guard-pattern skeleton + headers +
  build script). The template's own `build.sh` writes `hook.wasm`
  in *your* project dir — that's your binary to manage.

## Installing hooks

- **Testnet**: `tools/install-testnet.js` installs one compiled
  hook on a testnet account from a local testnet key file. It
  computes HookOn from `--on` type names, supports `--collect`
  (hsfCOLLECT) for Cron hooks, and refuses — exit 3, before loading
  its signing library — any `--network` other than `xahau-testnet`
  and any RPC endpoint other than `https://xahau-test.net`.
  Run `cd tools && npm install` once first.
- **Mainnet**: not supported, by design, full stop. A mainnet
  install is a human with Xaman reviewing a SetHook whose CreateCode
  hash they have verified against source they trust — outside this
  skill.

## Commands

```
xahau-hooks inspect <account> [--network xahau|xahau-testnet] [--json]
xahau-hooks verify  <account> [--network ...]
xahau-hooks explain <account|HookHash> [--network ...]
xahau-hooks registry [--json]
xahau-hooks scaffold <dir>
xahau-hooks build <source.c>
xahau-hooks version
```

Default network is `xahau` (mainnet, read-only). Everything except
`build`/`scaffold`/`registry`/`version` is a live read.

## Trap rules (the short list)

1. HookOn is computed, never transcribed. Bit 22 is backwards.
2. Inspect via `account_objects` + HookDefinition, never
   `account_info` — it doesn't render hooks.
3. A Cron tick with zero HookExecutions means the collect flags
   are missing (hsfCOLLECT on the hook, asfTshCollect on the
   account) — not that Cron is broken.
4. Gate before you emit, fail closed: a premature emitted
   ClaimReward burns its fee and claims nothing.
5. Stock xrpl-py's codec has no Xahau definitions (SetHook
   included). Reads here are plain JSON-RPC; testnet signing uses
   xahau.js. Don't try to force xrpl-py.
6. Public-node HTTPS needs a browser User-Agent + retries, and a
   JSON-RPC `result.error` is an error — never an empty result.
   Large responses (HookDefinitions) truncate in transit; retry.
7. Evidence classes don't promote. A hash that merely *looks*
   familiar, or source that compiles to a *different* hash, stays
   OBSERVED.
8. No .wasm in the repo. Source + hashes travel; binaries are
   built locally and verified against the hashes.

## Related skills and resources

- The book: Xahau, Built in the Open (https://terramike369.gitbook.io/xahau-hooks) — both
  skills, the known-hooks registry and the guides.

- Sibling: xahau-agent-skill
  (https://github.com/terramike/xahau-agent-skill) — propose-only
  agent writes via Xaman phone tap; never installs Hooks.
- Development companion: XRPDomains' xahau-hooks-dev
  (https://github.com/XRPDomains/xahau-hooks-dev) — deep build/review
  loop with mock runtime and artifact provenance.
- Official: Hooks Builder (https://builder.xahau.network) and the
  Hooks docs (https://xahau.network/docs/hooks/).
- The registry in this repo is also published as fetchable JSON
  (registry.json, schema xahau-known-hooks/1) — see REGISTRY.md.
  It is generated from the CLI registry; never edit it by hand.
