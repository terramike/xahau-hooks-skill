# QUICKSTART — your first hook, inspected and built

One page. Reads happen on mainnet (safe — nothing is signed or
submitted); building and installing happen on **testnet**, where
mistakes are free.

## 1. Install

```bash
git clone https://github.com/terramike/xahau-hooks-skill
cd xahau-hooks-skill
./install.sh
cd tools && npm install   # hooks-compiler + xahau.js (Node ≥ 20.12)
```

## 2. Inspect a real hooked account (mainnet, read-only)

One Xahau's XAH/RVN pool is a blackholed account running four
hooks. Look at it:

```bash
xahau-hooks inspect rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT
xahau-hooks verify  rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT
xahau-hooks explain rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT
```

You'll see the AMM hook at slot 0, Odin's Eye Raven at slot 1,
BA-cron at slot 2 (install Flags 4 — it runs on Cron), and the
escape hatch at slot 3 — all identified **OBSERVED**: real hashes,
seen on-ledger, code not reproduced from source. `verify` tells
you exactly that, per hook.

## 3. Build your first hook

```bash
xahau-hooks scaffold my-hook
xahau-hooks build my-hook/hook.c
#   source: my-hook/hook.c
#   size: 183 bytes
#   sha256: …
#   hookhash: …
```

The build runs in a temp dir — no `.wasm` lands in your project or
this repo. Edit `my-hook/hook.c` (the guard pattern and the rules
are in its header comment) and rebuild; the hashes change with the
code, deterministically.

Sanity-check determinism against a known answer — the lab's
payment filter must reproduce its recorded hashes exactly:

```bash
xahau-hooks build examples/lab-hooks/minpay.c
#   size: 510 bytes
#   sha256: 3e544769553d24df7ca3df9193827459a21d4e84227d04ae9f6ec4a2be1f91ee
#   hookhash: 166F9046536385B625C4CEE072984384019420657A7DFEC0040D4BAAFD80928D
```

## 4. Install it on testnet

Fund a throwaway testnet account at the faucet
(https://xahau-test.net — POST an address to `/accounts`, or use
the testnet explorer), keep its seed in a local JSON file
`{"seed": "s…"}`, build the `.wasm` where you can manage it
(the template's `./build.sh` writes `hook.wasm` in your project),
then:

```bash
node tools/install-testnet.js \
  --wasm my-hook/hook.wasm \
  --key-file my-testnet-keys.json \
  --namespace-string "my-first-hook" \
  --on Payment
```

Try `--network xahau` and watch it refuse. That refusal — exit 3,
before any key is read or any network call made — is the point.

Then inspect your own account and watch your hook identify as
UNKNOWN (it's not in the registry — yet):

```bash
xahau-hooks inspect <your-testnet-address> --network xahau-testnet
```

## 5. Go deeper

`SKILL.md` is the knowledge base: HookOn's inverted bitfield, Cron
mechanics (hsfCOLLECT + asfTshCollect), the emitted-ClaimReward
fee trap and the fail-closed gate that avoids it, and the eight
trap rules. `examples/lab-hooks/autoclaim.c` is the full worked
example — a Cron-driven reward claimer proven end-to-end on
testnet.
