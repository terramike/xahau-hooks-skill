# Xahau Cron, Practically — the guide we couldn't find

*How Xahau's Cron actually works, what it takes to make an account
run itself, and the pattern behind a fail-closed auto-claim hook.
Written from a live testnet build (December 2026), with receipts.*

Every other automation story in crypto needs a server, a bot, or a
keeper network watching the chain and poking your contract. Xahau
has something better built into the ledger itself: **Cron** — a
scheduled, repeating wake-up call that the network delivers to your
account's Hook, whether or not anyone is awake. No infrastructure.
No custody. The ledger is the alarm clock.

This guide exists because when we went to build on Cron, the pieces
were scattered across protocol docs, a Decentralization Initiative
write-up, and other people's production hooks. Here it is in one
place, in the order you actually need it.

## The mental model

A **CronSet** transaction (type 93) creates a **Cron object** on
your account. When the schedule fires, the engine inserts a **Cron
pseudo-transaction** (type 92) — it looks like a transaction with
`Account` set to the zero account, `Fee: "0"`, and `Owner` naming
your account — and your Hook executes on it like any other trigger.
The Cron object **persists on the ledger**: after each tick its
`RepeatCount` decrements and its next fire time advances by
`DelaySeconds`. The Hook does not need to re-arm anything to stay
alive; the schedule is a ledger object, not a Hook trick.

## The three-part key (all three, or nothing fires)

Cron collection only happens when **all three** of these are true:

1. **The Hook carries the `hsfCOLLECT` flag** (Hook Flags = 4),
   set at SetHook time.
2. **The account carries `asfTshCollect`** (AccountSet SetFlag 11;
   it appears in the account's ledger `Flags` as bit `0x02000000`).
3. **The Hook's `HookOn` admits transaction type 92 (Cron).**
   Remember HookOn is an active-low bitmask with an inversion at
   bit 22 — compute it, never hand-type it. (Our companion skill's
   `xahau-hooks` tooling and tests pin the exact values.)

Miss any one of the three and Cron ticks simply never reach your
Hook — silently. If your Cron hook "does nothing," check the flags
before you check the code.

## CronSet anatomy

- `StartTime` — Ripple-epoch seconds; `0` means the first tick
  comes at the next opportunity.
- `DelaySeconds` — the interval between ticks.
- `RepeatCount` — 1–256 per CronSet. `DelaySeconds` and
  `RepeatCount` must both be present or both absent. A later
  CronSet can extend or replace the schedule.
- Our proven testnet install: `StartTime 0, DelaySeconds 60,
  RepeatCount 6` — a tick a minute, six times, each one visible on
  the ledger as its own pseudo-transaction.
- A production reward-claim install (below): `DelaySeconds` ≈
  2,599,980 plus margin, `RepeatCount 256` — roughly monthly ticks
  for years.

## The reference pattern: a fail-closed auto-claim

The Balance Reward (Xahau's native account reward) becomes
claimable 2,599,980 seconds — 30 days, 2 hours, 13 minutes — after
the account's `RewardTime`. Claiming early is not free: a premature
ClaimReward fails with `tecHOOK_REJECTED` **and burns its fee**.
(We learned that on mainnet in September 2026, with a hand-run
claim. It is the most instructive 0.015 XAH we ever spent.)

So the hook's job is not really "claim." It is **"claim only when
due, and prove you checked."** Our AutoClaim hook (testnet-proven,
source in this repo under `examples/lab-hooks/autoclaim.c`) works
like this:

1. On each Cron tick, the hook reads **its own account's
   `RewardTime`** from its AccountRoot, in-hook: build the
   account keylet (`util_keylet`), slot it (`slot_set`), take the
   subfield (`slot_subfield(sfRewardTime)`), read the slot.
2. It also reads its own Hook State key `LAST` — the last time it
   emitted a claim.
3. The gate is `max(RewardTime, LAST) + 2,599,980`. If the current
   ledger time is earlier, the hook **accepts the tick and does
   nothing** — no emitted transaction, no fee, no noise.
4. If the gate passes, the hook emits exactly one transaction: a
   fixed **ClaimReward** template naming its own account, with
   `Issuer` set to the genesis account
   (`rHb9CJAWyB4rj91VRWn96DkukG4bwdtyTh`) — a ClaimReward without
   the genesis Issuer is malformed and never reaches the ledger.
5. Its `HookOn` admits only **Cron (92), SetHook (22) and Invoke
   (99)**. Payments and everything else pass through untouched —
   verified on testnet: a Payment to the account shows
   `HookExecutions: []`.

Fail-closed is the whole design: every uncertainty resolves to
"don't emit." The incumbent ecosystem auto-claimer gates more
loosely; on a fee-burning failure mode, loose is expensive.

### Receipts (Xahau testnet, December 2026)

- Hook account: `ra6xvADhAEefr7GpZnMsxYufVtRe3c3on4`
- HookHash: `C37F46E60A3F5D7924E76AC41F8AFA7B65128D71D9459AD5B4E942C2D6638BE4`
- SetHook: `FA025001814ED0C94EDE968D446CEC19AE21D1D716AC7D64A4654977518436DB`
- First tick emitted a ClaimReward that validated `tesSUCCESS`:
  `A9E576E281F41A0B45DEC080BBDB01F5CE6E64BED415DC49EA826E64D00609AE`
  — with `EmitDetails.EmitHookHash` matching the hook and
  `EmitParentTxnID` pointing at the Cron tick that caused it.
  `RewardTime` appeared on the account (the first claim is also
  the opt-in). Ticks 2 and 3, inside the cooldown, emitted nothing:
  exactly one ClaimReward in the account's history, zero burned
  fees. Inspect the account yourself with this skill:
  `xahau-hooks inspect ra6xvADhAEefr7GpZnMsxYufVtRe3c3on4 --network xahau-testnet`.

## Traps we can save you from

- **Flags before code.** A silent Cron is almost always a missing
  flag (see the three-part key), not a broken hook.
- **Premature claims burn fees.** Gate on `RewardTime`, in-hook,
  every tick. Never emit on a schedule alone.
- **ClaimReward needs the genesis Issuer.** Forget it and the
  transaction is malformed.
- **`account_info` won't show you the hooks.** Read
  `account_objects` for the installed Hook objects, and the
  HookDefinition ledger entry for `HookOn` and the namespace —
  current node builds don't render them on the account object.
- **HookOn is computed, not typed.** The active-low rule plus the
  bit-22 inversion has bitten everyone once. Use a tested encoder.
- **Emitted transactions pay their own fees** from the hook
  account's balance. Keep the account funded above reserve + fees,
  or your automation dies quietly.
- **Test at 60 seconds, ship at 30 days.** The mechanism is
  identical; only `DelaySeconds` changes. Prove the tick chain
  where you can watch it, then set the production interval.

## Honest limits

The ~30-day production cadence is proven *by mechanism*: the full
chain (CronSet → ticks → gated emit → validated ClaimReward) ran
live at a 60-second cadence with the production delay constant
compiled into the gate. Nobody has watched a 30-day tick land yet —
including us. When ours does, this guide gets a dated addendum.

## Where to go next

- The hook source and its testnet evidence: `examples/lab-hooks/`
  in this repository; the full build log is our lab's H1 record.
- Inspect or verify any account's hooks: this skill's `inspect`,
  `verify` and `explain` commands, and the known-hooks registry.
- Building hooks with a deep dev loop (mock runtime, guard
  diagnostics): XRPDomains'
  [xahau-hooks-dev](https://github.com/XRPDomains/xahau-hooks-dev).
- The propose-only agent skill that pairs with this one:
  [xahau-agent-skill](https://github.com/terramike/xahau-agent-skill)
  — it can propose claims, but it can never install a hook. That
  boundary is deliberate.

*Corrections welcome — open an issue with a transaction hash, not
an opinion.*
