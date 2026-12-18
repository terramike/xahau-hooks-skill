# Xahau Known-Hooks Registry

A public, fetchable list of known Xahau Hooks, identified by
HookHash, with the evidence for each identification stated plainly.

Machine-readable version: [`registry.json`](registry.json)
(schema `xahau-known-hooks/1`). Tools, explorers, and agents are
welcome to fetch it; please link back to this page so readers see
the evidence classes below.

## Evidence classes — they never blur

- **VERIFIED-SOURCE** — we compiled the published source ourselves
  with the documented toolchain and the resulting module's
  SHA-512Half equals this hash. The code on-chain is the code you
  can read.
- **OBSERVED** — this exact hash was seen installed on real
  accounts. The code was **not** reproduced from source.
  Identification is by hash and reputation, not by verified code.
- **UNKNOWN** — not in this registry. That is not the same as
  malicious. It means: do not trust it until its hash is matched to
  published, reviewed source.

## Current entries (8)

| Hook | Evidence | Fires on | Can reject? |
|---|---|---|---|
| MinPay — minimum-payment filter | VERIFIED-SOURCE | Payment | Yes |
| CronPoke — Cron trigger proof | VERIFIED-SOURCE | SetHook, Cron, Invoke | No |
| AutoClaim — fail-closed reward auto-claim | VERIFIED-SOURCE | SetHook, Cron, Invoke | No |
| BA-cron — Balance Reward auto-claim (Cbot Labs) | OBSERVED | Cron, Invoke | No |
| Odin's Eye Raven — account guard (Cbot Labs) | OBSERVED | Payment, Remit, Invoke | Yes |
| One Xahau AMM pool hook — original build | OBSERVED | Payment, Remit, Invoke | Yes |
| One Xahau AMM pool hook — security-patched build | OBSERVED | Payment, Remit, Invoke | Yes |
| One Xahau escape-hatch hook | OBSERVED | SetHook, Invoke | No |

Full hashes, summaries, what each hook emits, and whether it can
move funds are in `registry.json`. To check an account against
this registry:

```bash
xahau-hooks verify <account>
```

## Submit a hook

Open a pull request adding one entry to the registry with:

1. HookHash (64 hex) and, if known, the module SHA-256 and size.
2. Where it was observed (account + network + date), or the
   published source and exact build steps that reproduce the hash.
3. What it fires on, what it emits, whether it can reject, and
   whether it can move funds — each claim tied to evidence, not
   marketing copy.
4. A provenance record if you have one: source commit, toolchain
   versions, build command, resulting hashes.

Rules: no `.wasm` binaries in submissions (source + hashes only);
VERIFIED-SOURCE is earned by reproduction, never claimed; if a
published source compiles to a different hash than the live module,
the entry stays OBSERVED with the discrepancy explained — see
BA-cron for the worked example.

## Badge

Verified-source hooks may link this badge to their registry entry:

```markdown
[![Xahau Known-Hooks Registry: VERIFIED-SOURCE](https://img.shields.io/badge/Xahau%20registry-VERIFIED--SOURCE-brightgreen)](https://github.com/terramike/xahau-hooks-skill/blob/main/REGISTRY.md)
```

A badge is a link to evidence, not a safety certification. Read
the entry, read the source, and verify the hash yourself before
installing anything on an account that holds value.
