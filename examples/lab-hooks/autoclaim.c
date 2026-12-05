/**
 * autoclaim.c — H1 Stage 2: our own Balance-Reward auto-claim hook.
 * Xahau TESTNET only (lab build; not installed anywhere else).
 *
 * WHAT IT DOES
 *   On a Cron tick (or an external Invoke "poke"), emit exactly one
 *   transaction type — a ClaimReward for the hook's OWN account with
 *   Issuer = the Xahau genesis account — and only when the account is
 *   actually eligible. Between claims it is a cheap no-op.
 *
 * TRIGGER DISCIPLINE (mirrors BA-cron, Cbot Labs)
 *   Installed with HookOn firing ONLY on Cron(92), SetHook(22),
 *   Invoke(99) — computed by the installer from the active-low bit rule,
 *   never hand-typed. Payments and every other transaction type never
 *   invoke this hook at all. A SetHook (re)install accepts early and
 *   stages NO claim (BA-cron v2 lesson: a maintenance SetHook must not
 *   carry a claim side-effect).
 *
 * ELIGIBILITY GATE — why it exists
 *   A premature ClaimReward is rejected by the genesis reward hook
 *   (tecHOOK_REJECTED) and BURNS the emitted transaction's fee (learned
 *   on mainnet, Sep 2025 — the "wait 2,052,201 seconds" tuition). So the
 *   hook checks eligibility BEFORE emitting, using two signals and
 *   gating on the LATER of the two (it can only ever delay a claim,
 *   never cause a premature emit):
 *     1. The account's own AccountRoot sfRewardTime, read in-hook via
 *        util_keylet + slot_set + slot_subfield (the documented slot
 *        pattern; BA-cron reads the same field). RewardTime is the
 *        start of the current reward window; the documented claim
 *        delay is REWARD_DELAY = 2,599,980 s (30 d, 2 h, 13 min).
 *     2. Hook state key "LAST": the ledger time of OUR last emit,
 *        written on every emit. This covers the window before the
 *        first successful claim lands (RewardTime absent/unprimed) and
 *        any later RewardTime read failure — where BA-cron is
 *        fail-open (falls through to emit), we are fail-closed.
 *   If neither signal exists, the account has never claimed and we have
 *   never emitted: eligible (the first ClaimReward is the opt-in/prime).
 *
 * VALUE SAFETY
 *   The emit template is a fixed 251-byte ClaimReward serialization
 *   (layout cross-checked against BA-cron's chain-extracted template
 *   and the field-code table in sfcodes.h). The only fields filled at
 *   runtime are First/LastLedgerSequence, Fee, Account (= hook_account,
 *   our own account) and EmitDetails. Issuer is a compile-time constant
 *   (genesis AccountID B5F76279...F937E8 = rHb9CJAWyB4rj91VRWn96DkukG4bwdtyTh,
 *   verified by decoding the address). There is no code path that emits
 *   any other transaction type or names any other account.
 */
#include "hookapi.h"

/* ttCRON / ttHOOK_SET: values from the testnet definitions snapshot
 * (TRANSACTION_TYPES: Cron = 92) and macro.h (ttHOOK_SET = 22). */
#ifndef ttCRON
#define ttCRON 92
#endif
#ifndef ttHOOK_SET
#define ttHOOK_SET 22
#endif

/* Documented genesis reward claim delay: 30 days, 2 hours, 13 minutes. */
#define REWARD_DELAY 2599980ULL

/* ClaimReward emit template (251 bytes), file scope so it lowers to a
 * wasm data segment (a local aggregate would lower to a memcpy import,
 * which the HookSet rejects — BA-cron's documented lesson).
 * Runtime-filled offsets:
 *   [15..18] FirstLedgerSequence (u32 BE)   [21..24] LastLedgerSequence
 *   [26..33] Fee (u64 BE, native-tagged)    [71..90] Account (20 B)
 *   [113..250] EmitDetails (138 B, written by etxn_details)
 * Static: TransactionType = 98 (ClaimReward), Flags = 0,
 *         Issuer @ [93..112] = genesis AccountID. */
#define CR_SIZE     251U
#define CR_FLS_OUT  15U
#define CR_LLS_OUT  21U
#define CR_FEE_OUT  26U
#define CR_ACCT_OUT 71U
#define CR_EMIT_OUT 113U
#define CR_EMIT_LEN 138U

static uint8_t txn[CR_SIZE] = {
    0x12, 0x00, 0x62,                               /* TransactionType = ClaimReward (98) */
    0x22, 0x00, 0x00, 0x00, 0x00,                   /* Flags = 0 */
    0x24, 0x00, 0x00, 0x00, 0x00,                   /* Sequence (emit fills) */
    0x20, 0x1A, 0x00, 0x00, 0x00, 0x00,             /* FirstLedgerSequence (we fill) */
    0x20, 0x1B, 0x00, 0x00, 0x00, 0x00,             /* LastLedgerSequence (we fill) */
    0x68, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, /* Fee (we fill) */
    0x73, 0x21,                                     /* SigningPubKey (33 B, emit fills) */
    0, 0, 0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 0, 0, 0,  0,
    0x81, 0x14,                                     /* Account (20 B, we fill) */
    0, 0, 0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 0, 0, 0,  0, 0, 0, 0,
    0x84, 0x14,                                     /* Issuer (genesis, constant) */
    0xB5, 0xF7, 0x62, 0x79, 0x8A, 0x53, 0xD5, 0x43, 0xA0, 0x14,
    0xCA, 0xF8, 0xB2, 0x97, 0xCF, 0xF8, 0xF2, 0xF9, 0x37, 0xE8
    /* [113..250] EmitDetails — zero here, written by etxn_details */
};

int64_t cbak(uint32_t reserved)
{
    accept(SBUF("h1-autoclaim: callback."), 0);
    return 0;
}

int64_t hook(uint32_t reserved)
{
    _g(1, 1);  // guard: hook body runs at most once

    int64_t tt = otxn_type();

    /* A (re)install must not stage a claim (BA-cron v2 lesson). */
    if (tt == ttHOOK_SET)
        accept(SBUF("h1-autoclaim: no claim on SetHook."), 0);

    /* HookOn should already restrict us to Cron + Invoke; belt and
     * braces: anything else passes untouched. */
    if (tt != ttCRON && tt != ttINVOKE)
        accept(SBUF("h1-autoclaim: ignored trigger."), 0);

    uint8_t hook_acc[20];
    if (hook_account(SBUF(hook_acc)) != 20)
        rollback(SBUF("h1-autoclaim: hook_account failed."), 1);

    int64_t now = ledger_last_time();
    if (now < 0)
        rollback(SBUF("h1-autoclaim: ledger_last_time failed."), 2);

    /* ---- eligibility gate: last = max(RewardTime, state LAST) -------- */
    uint64_t last = 0;

    /* Signal 1: own AccountRoot RewardTime via the slot pattern. */
    {
        uint8_t kl[34];
        if (util_keylet(SBUF(kl), KEYLET_ACCOUNT, hook_acc, 20, 0, 0, 0, 0) == 34 &&
            slot_set(SBUF(kl), 1) == 1 &&
            slot_subfield(1, sfRewardTime, 2) == 2)
        {
            uint8_t rt[4];
            if (slot(SBUF(rt), 2) == 4)
            {
                uint64_t v = ((uint64_t)rt[0] << 24) | ((uint64_t)rt[1] << 16) |
                             ((uint64_t)rt[2] << 8)  |  (uint64_t)rt[3];
                if (v > last)
                    last = v;
            }
        }
    }

    /* Signal 2: hook state "LAST" = ledger time of our last emit (8 B BE). */
    {
        uint8_t sv[8];
        if (state(SBUF(sv), "LAST", 4) == 8)
        {
            uint64_t v = 0;
            for (int i = 0; _g(2, 9), i < 8; ++i)
                v = (v << 8) | (uint64_t)sv[i];
            if (v > last)
                last = v;
        }
    }

    if (last != 0 && (uint64_t)now < last + REWARD_DELAY)
        accept(SBUF("h1-autoclaim: cooldown, no emit."), 0);

    /* ---- eligible: emit the one and only ClaimReward ------------------ */
    if (etxn_reserve(1) != 1)
        rollback(SBUF("h1-autoclaim: etxn_reserve failed."), 3);

    for (int i = 0; _g(3, 21), i < 20; ++i)
        txn[CR_ACCT_OUT + i] = hook_acc[i];

    uint32_t seq = (uint32_t)ledger_seq();
    uint32_t fls = seq + 1U;
    uint32_t lls = seq + 5U;
    txn[CR_FLS_OUT + 0] = (uint8_t)(fls >> 24); txn[CR_FLS_OUT + 1] = (uint8_t)(fls >> 16);
    txn[CR_FLS_OUT + 2] = (uint8_t)(fls >> 8);  txn[CR_FLS_OUT + 3] = (uint8_t)(fls);
    txn[CR_LLS_OUT + 0] = (uint8_t)(lls >> 24); txn[CR_LLS_OUT + 1] = (uint8_t)(lls >> 16);
    txn[CR_LLS_OUT + 2] = (uint8_t)(lls >> 8);  txn[CR_LLS_OUT + 3] = (uint8_t)(lls);

    if (etxn_details(txn + CR_EMIT_OUT, CR_EMIT_LEN) != CR_EMIT_LEN)
        rollback(SBUF("h1-autoclaim: etxn_details failed."), 4);

    int64_t fee = etxn_fee_base(txn, CR_SIZE);
    if (fee < 0)
        rollback(SBUF("h1-autoclaim: etxn_fee_base failed."), 5);

    uint64_t feeval = 0x4000000000000000ULL | (uint64_t)fee;  /* native amount tag */
    for (int i = 0; _g(4, 9), i < 8; ++i)
        txn[CR_FEE_OUT + i] = (uint8_t)(feeval >> (56 - 8 * i));

    uint8_t emit_hash[32];
    if (emit(SBUF(emit_hash), txn, CR_SIZE) < 0)
        rollback(SBUF("h1-autoclaim: emit failed."), 6);

    /* Record the emit BEFORE accepting, so later ticks gate on state even
     * if the RewardTime read path ever fails. A state write failure is
     * non-fatal: after a successful claim, RewardTime governs. */
    {
        uint8_t sv[8];
        uint64_t v = (uint64_t)now;
        for (int i = 7; _g(5, 9), i >= 0; --i)
        {
            sv[i] = (uint8_t)(v & 0xFFU);
            v >>= 8;
        }
        state_set(SBUF(sv), "LAST", 4);
    }

    accept(SBUF("h1-autoclaim: claim emitted."), 0);

    return 0;  // unreachable; every path terminates above
}
