/**
 * hook.c — starter hook for the Xahau Hooks Skill template.
 *
 * What this skeleton does: NOTHING but accept, with a distinct return
 * string so you can see it fire in transaction metadata
 * (sfHookExecutions). It is the safe starting shape — replace the
 * middle with your logic, keep the discipline:
 *
 *   1. _g(1, 1) FIRST. Every hook body starts with the guard macro;
 *      every loop you add must be guarded with _g(id, max) too. The
 *      ledger validator rejects unguarded modules.
 *   2. Decide per trigger. otxn_type() tells you what fired you.
 *      Only handle the transaction types your HookOn admits — and
 *      remember HookOn is COMPUTED at install time (active-low,
 *      bit 22 active-high), never hand-typed.
 *   3. Terminate every path with accept() or rollback(). Falling off
 *      the end is a bug.
 *   4. If you emit transactions, gate FIRST and fail CLOSED: a
 *      premature emitted ClaimReward is rejected by the genesis hook
 *      and still burns its fee. See examples/lab-hooks/autoclaim.c
 *      for the fail-closed pattern (read RewardTime in-hook + track
 *      your last emit in hook state).
 *   5. Keep it small and deterministic. Max module size 65,535
 *      bytes; no floating point; no unbounded loops.
 *
 * Build:  ../build.sh   (or: xahau-hooks build hook.c)
 * Install: TESTNET ONLY, via tools/install-testnet.js in the skill
 * repo. This skill never installs hooks on mainnet.
 */
#include "hookapi.h"

int64_t hook(uint32_t reserved)
{
    _g(1, 1);  // guard: this hook body runs at most once per trigger

    /* What fired us? Common types (see sfcodes.h / server definitions):
     *   ttPAYMENT (0)   — a payment touched this account
     *   ttSET_HOOK (22) — the hook set on this account changed
     *   ttCRON (92)     — a Cron schedule tick (needs hsfCOLLECT on the
     *                     hook + asfTshCollect on the account)
     *   ttINVOKE (99)   — someone invoked this account's hooks directly
     */
    int64_t tt = otxn_type();

    if (tt == ttPAYMENT)
    {
        // TODO: your payment logic here. Read fields with
        // otxn_field(), e.g. the amount:
        //   uint8_t amt[48];
        //   int64_t len = otxn_field(SBUF(amt), sfAmount);
        // Roll back to refuse the transaction:
        //   rollback(SBUF("starter: refused"), 1);
        accept(SBUF("starter: payment seen"), 0);
    }

    accept(SBUF("starter: ok"), 0);

    return 0;  // unreachable; every path terminates above
}

/* Optional: the callback hook. If you emit transactions, cbak() runs
 * when an emitted transaction is accepted or fails. Uncomment and
 * export nothing extra — the compiler exports cbak automatically when
 * it is defined.
 *
 * int64_t cbak(uint32_t reserved)
 * {
 *     _g(1, 1);
 *     accept(SBUF("starter: callback"), 0);
 *     return 0;
 * }
 */
