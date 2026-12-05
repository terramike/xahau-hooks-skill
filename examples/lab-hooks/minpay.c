/**
 * h0-minpay.c — H0 spike hook (Xahau TESTNET only).
 *
 * A minimum-payment filter built directly on the docs.xahau.tools
 * "Payment Filter" example (native-only AMOUNT_TO_DROPS variation):
 *   - non-Payment transactions: accept immediately
 *   - native XAH payments below 1 XAH (1,000,000 drops): rollback
 *   - native XAH payments of 1 XAH or more: accept
 *   - IOU payments: accept (this spike polices native XAH only)
 *
 * Distinct accept/rollback strings + codes land in the transaction
 * metadata (sfHookExecution), which is the firing evidence we capture.
 */
#include "hookapi.h"

int64_t hook(uint32_t reserved)
{
    _g(1, 1);  // guard: hook body runs at most once

    if (otxn_type() != ttPAYMENT)
        accept(SBUF("h0-minpay: not a payment, pass"), 0);

    uint8_t amt[48];  // large enough for XAH (8) or IOU (48)
    int64_t len = otxn_field(SBUF(amt), sfAmount);
    if (len < 0)
        rollback(SBUF("h0-minpay: no amount field"), 1);

    if (len == 8)  // native XAH
    {
        int64_t drops = AMOUNT_TO_DROPS(amt);
        if (drops < 0)
            rollback(SBUF("h0-minpay: bad native amount"), 2);
        if (drops < 1000000)
            rollback(SBUF("h0-minpay: below 1 XAH minimum"), 3);
    }

    accept(SBUF("h0-minpay: ok"), 0);

    return 0;  // unreachable; every path terminates above
}
