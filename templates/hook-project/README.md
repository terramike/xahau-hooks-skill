# Hook project template

A minimal, correct starting point for a Xahau hook, from the
**Xahau Hooks Skill**. Scaffolded by `xahau-hooks scaffold <dir>`.

## Layout

- `hook.c` — the starter hook. Accepts everything, says so in its
  return strings, and shows the guard pattern. Replace the middle;
  keep the discipline in the header comment.
- `include/` — the canonical hook headers from xahaud
  (`hook/genesis/headers`): `hookapi.h`, `macro.h`, `sfcodes.h`,
  `extern.h`, `error.h`, `types.h`. The compiler does not bundle
  headers; these are the ones the lab builds were verified against.
- `build.sh` — compiles `hook.c` to `hook.wasm` beside the script.

## Build

```bash
./build.sh
# or, from anywhere, via the skill CLI (temp-dir build, prints hashes):
xahau-hooks build hook.c
```

Output is deterministic: same source + headers + hooks-compiler
version + `-Oz` ⇒ identical bytes, identical HookHash
(SHA-512Half of the module).

## Install — TESTNET ONLY

This skill never installs hooks on mainnet. To try your hook on
Xahau testnet with a throwaway testnet account:

```bash
# from the skill repo root, once:  cd tools && npm install
node tools/install-testnet.js \
  --wasm /path/to/hook.wasm \
  --key-file /path/to/testnet-keys.json \
  --namespace-string "my-first-hook" \
  --on Payment
```

The installer hard-refuses any network except Xahau testnet
(NetworkID 21338). For a Cron hook, add `--collect` and first run an
AccountSet with SetFlag 11 (asfTshCollect) on the account — see
SKILL.md, "Cron mechanics".

## Before you trust any hook (including your own)

- Compute HookOn from the bit rule; never transcribe a literal.
- Hash-verify: the HookHash of the module you compiled must equal
  the hash on-ledger (`xahau-hooks inspect <account>`).
- Read SKILL.md's trap rules — each one was learned on-ledger.
