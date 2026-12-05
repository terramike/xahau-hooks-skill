/**
 * cronpoke.c — H1 Stage 1: minimal Cron-trigger proof hook (Xahau TESTNET only).
 *
 * Purpose: prove the Cron mechanism fires a hook with NO incoming payment.
 * The hook does nothing but accept with a distinctive string per trigger
 * class, so the Cron pseudo-transaction's sfHookExecution metadata is the
 * evidence:
 *   - fired by a Cron pseudo-tx  -> "h1-cron: tick"
 *   - fired by anything else     -> "h1-cron: other"
 *
 * Installed (by the Stage 1 driver) with HookOn = fire on Cron(92),
 * SetHook(22), Invoke(99) only, Hook Flags = hsfCOLLECT (4), on an account
 * with asfTshCollect (AccountSet SetFlag 11) — the documented prerequisites
 * for a Cron tick to execute a hook (xahau.network CronSet docs; BA-cron
 * operating notes, Cbot Labs).
 */
#include "hookapi.h"

/* ttCRON is not in the lab header set; value 92 is from the testnet's own
 * `server_info` definitions snapshot (TRANSACTION_TYPES: Cron = 92). */
#ifndef ttCRON
#define ttCRON 92
#endif

int64_t hook(uint32_t reserved)
{
    _g(1, 1);  // guard: hook body runs at most once

    if (otxn_type() == ttCRON)
        accept(SBUF("h1-cron: tick"), 0);

    accept(SBUF("h1-cron: other"), 0);

    return 0;  // unreachable; every path terminates above
}
