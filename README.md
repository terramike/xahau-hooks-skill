# Xahau Hooks Skill

Let your AI agent understand Xahau **Hooks** — inspect what's
installed on any account, verify hooks against published source,
explain them in plain language, and build new ones safely.

Hooks are Xahau's smart contracts: small programs installed on a
single account that run when transactions touch it. They power the
network's DeFi (One Xahau's AMM pools are blackholed accounts whose
funds only hooks can move), its reward auto-claimers, and its
account guards. They are also, by design, hard to eyeball: a hook
is 64 hex characters of hash, and its trigger set is an inverted
bitfield. This skill is the companion that makes them legible.

*Companion to the [Xahau Agent Skill](https://github.com/terramike/xahau-agent-skill):
that skill moves value under a propose → phone-tap boundary and
contains no SetHook on purpose. This one is the developer +
inspector side of the same ecosystem.*

## The safety model

- **No mainnet installs, ever.** Nothing here can submit a SetHook
  to mainnet or hold a mainnet key. The one installer
  (`tools/install-testnet.js`) hard-refuses every network except
  Xahau testnet — in code, before it loads its signing library —
  and a test proves the refusal order.
- **Reads are read-only.** Inspect / verify / explain sign nothing
  and submit nothing, on either network.
- **Hash-verify before trusting.** Every known hook in the registry
  carries an evidence class — VERIFIED-SOURCE (we compiled the
  published source and the hash matches), OBSERVED (seen on-ledger,
  code not reproduced), or UNKNOWN (not matched to source — not
  the same as malicious, but not trusted either). The classes never
  blur: BA-cron's source compiles to a *different* hash than its
  live module (a retired toolchain), so BA-cron stays OBSERVED
  with the explanation attached.
- **No .wasm in this repo.** Hooks travel as C source + hashes.
  Builds happen locally (in a temp dir via the CLI) and are
  verified against the recorded hashes.

## Install

```bash
git clone https://github.com/terramike/xahau-hooks-skill
cd xahau-hooks-skill
./install.sh          # links xahau-hooks into ~/.local/bin, runs the tests
cd tools && npm install   # once: hooks-compiler + xahau.js for build/install
```

Python 3.9+ (stdlib only) for the CLI; Node ≥ 20.12 for the tools.

## Quick taste

```bash
# What hooks are on this account, and what do they fire on?
xahau-hooks inspect rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT

# Can I trust them? (evidence class per hook)
xahau-hooks verify rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT

# Explain one account's hooks like I'm five — then like I'm a dev
xahau-hooks explain rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT

# Start and build your own hook
xahau-hooks scaffold my-first-hook
xahau-hooks build my-first-hook/hook.c
#   size: 183 bytes · sha256: … · hookhash: …
```

## What's inside

- `bin/xahau-hooks` — the CLI (inspect / verify / explain /
  registry / scaffold / build), Python stdlib only.
- `SKILL.md` — the knowledge base: the hook model, HookOn's
  inverted bitfield, Cron mechanics, emitted-transaction fee
  traps, where hook data actually lives on current node builds,
  and the trap rules.
- `examples/lab-hooks/` — the three hooks built and proven on
  testnet in the Alfred hooks lab: a payment filter, a Cron proof
  hook, and a fail-closed reward auto-claimer.
- `templates/hook-project/` — a guard-pattern starter project with
  the canonical xahaud headers.
- `tools/install-testnet.js` — the testnet-only installer.
- `tests/` — 139 checks: the HookOn codec pinned against live
  values, registry integrity, rendering against recorded live
  reads, deterministic-build reproduction, and the installer's
  refusal tests.

## Registry

- [`REGISTRY.md`](REGISTRY.md) — the known-hooks registry,
  human-readable; [`registry.json`](registry.json) is the same
  data as fetchable JSON (schema `xahau-known-hooks/1`),
  generated from the CLI registry by `tools/export-registry.py`.

## Guides

- [`CRON-GUIDE.md`](CRON-GUIDE.md) — Xahau Cron practically:
  the three-part key, CronSet anatomy, and the fail-closed
  auto-claim pattern, with live testnet receipts.

## Honest limitations

- Public Xahau nodes truncate large responses on some network
  paths; a HookDefinition fetch occasionally fails in transit.
  Inspect retries, then degrades (install + registry identification
  still render; triggers show as not decoded).
- The registry is small and grows by hand. Absence from it means
  "unverified", nothing more.
- Cron's production cadence (a ~30-day claim cycle) is proven by
  mechanism at a 60-second testnet cadence, not by waiting 30 days.

## Related work

- [Xahau, Built in the Open](https://terramike369.gitbook.io/xahau-hooks) — the book: both Xahau
  skills, the known-hooks registry and the guides, on GitBook.
- [This skill's wiki](https://github.com/terramike/xahau-hooks-skill/wiki)
  — the GitHub-native mirror: the registry, the Cron guide,
  AutoClaim, safety.

- [xahau-agent-skill](https://github.com/terramike/xahau-agent-skill)
  — the sibling agent skill: propose-only Xahau payments, claims and
  Remits signed by phone tap in Xaman. It never installs Hooks; this
  skill is how you inspect and verify the Hooks on any account.
- [xahau-hooks-dev](https://github.com/XRPDomains/xahau-hooks-dev)
  (XRPDomains) — a deep Hook *development* skill: project scaffolding,
  an offline mock runtime, guard-budget diagnostics and artifact
  provenance. Complementary to this one: they focus on building
  Hooks; this skill focuses on identifying and verifying Hooks
  already on the ledger.
- [Hooks Builder](https://builder.xahau.network) — the official
  browser IDE for developing and testnet-deploying Hooks, with five
  teaching templates (Starter, Firewall, Notary, Carbon, Peggy).
- [Xahau Hooks docs](https://xahau.network/docs/hooks/) — the
  official documentation.
- [One Xahau Hooks Toolkit](https://onexah.io/hooks) — installs
  BA-cron and the Odin's Eye Raven; both are entries in this skill's
  registry.

## License

MIT — see `LICENSE`.
