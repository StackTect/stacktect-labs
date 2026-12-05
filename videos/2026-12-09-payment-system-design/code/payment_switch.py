"""A tiny mock UPI-style payment switch: what happens to your money when a reply gets lost?
Run: python3 payment_switch.py   (prints the results and writes results-payment-switch.json + run-payment-switch.log next to this file)

Made-up world (NOT real UPI numbers): 100,000 shop payments of Rs 500. On purpose, far more messages get lost than in real life,
so the problems are easy to see:
- 1.5% of payments: the credit request to the shop's bank is lost  -> the shop was NOT paid, nobody knows.
- 1.5% of payments: the shop's bank credits the shop, but its reply is lost -> the shop WAS paid, nobody knows.
- Every status-check call (and every reversal message) is also lost 10% of the time.

The same random events are replayed for three designs:
  A  naive:          on a timeout the app shows "failed", and the customer pays again (a brand-new payment).
  B  status check:   on a timeout, ask the shop's bank about the SAME transaction ID (max 3 checks). Credited -> success.
                     Not credited -> reverse the debit. No answer after 3 checks -> stays "pending".
  C  B + reconcile:  later, compare the switch's log with both banks' ledgers, transaction by transaction, and fix every mismatch.

Money is kept in a double-entry ledger: every move is two entries (one account down, one up), never an edit.
Money that left the customer but hasn't reached the shop sits in an IN_TRANSIT account. Total of all accounts is always 0.
"""
import json, random, sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from machine import info  # noqa: E402

PAYMENTS, AMOUNT, SEED = 100_000, 500, 7
P_CREDIT_LOST = 0.015       # credit request never reaches the shop's bank
P_REPLY_LOST = 0.015        # shop credited, reply lost
P_CHECK_LOST = 0.10         # one status-check call (or a reversal message) gets no answer
MAX_CHECKS = 3


class Ledger:
    """Double-entry: post(from, to, amount) writes two entries. Balances are only ever computed from entries."""
    def __init__(self):
        self.entries = []          # (txn_id, account, +/- amount)
    def post(self, txn, frm, to, amount):
        self.entries.append((txn, frm, -amount))
        self.entries.append((txn, to, +amount))
    def balance(self, account):
        return sum(a for _, acc, a in self.entries if acc == account)
    def total(self):
        return sum(a for _, _, a in self.entries)


def events(rng):
    """Pre-draw the fate of every message so all three designs see the same world."""
    out = []
    for _ in range(PAYMENTS):
        r = rng.random()
        fate = "credit_lost" if r < P_CREDIT_LOST else "reply_lost" if r < P_CREDIT_LOST + P_REPLY_LOST else "ok"
        checks = [rng.random() >= P_CHECK_LOST for _ in range(MAX_CHECKS)]   # True = this check got an answer
        reversal_ok = rng.random() >= P_CHECK_LOST
        retry = rng.random()                                               # fate of a customer's second payment (design A)
        retry_fate = "credit_lost" if retry < P_CREDIT_LOST else "reply_lost" if retry < P_CREDIT_LOST + P_REPLY_LOST else "ok"
        out.append((fate, checks, reversal_ok, retry_fate))
    return out


def run(design, world):
    L = Ledger()
    shop_paid = defaultdict(int)     # payment number -> rupees the shop actually received for it
    status = {}                      # switch's view per txn: success / failed / reversed / pending
    stats = defaultdict(int)
    txn_no = 0

    def send(pay_no, fate):
        """One payment attempt. Returns (txn_id, what the switch knows)."""
        nonlocal txn_no
        txn_no += 1
        t = f"T{txn_no}"
        L.post(t, "CUSTOMER", "IN_TRANSIT", AMOUNT)            # payer bank debits
        if fate != "credit_lost":
            L.post(t, "IN_TRANSIT", "SHOP", AMOUNT)            # payee bank credits
            shop_paid[pay_no] += AMOUNT
        credited = fate != "credit_lost"
        return t, ("success" if fate == "ok" else "timeout"), credited

    for i, (fate, checks, reversal_ok, retry_fate) in enumerate(world):
        t, seen, credited = send(i, fate)
        if seen == "success":
            status[t] = "success"; continue
        stats["timeouts"] += 1
        if design == "A":
            status[t] = "failed"                               # app guesses "failed"
            t2, seen2, _ = send(i, retry_fate)                 # customer pays again
            status[t2] = "success" if seen2 == "success" else "failed"
            stats["paid_again"] += 1
            continue
        # B / C: ask about the SAME transaction ID
        answer = next((n + 1 for n, ok in enumerate(checks) if ok), None)
        if answer is None:
            status[t] = "pending"; stats["pending_after_checks"] += 1; continue
        stats["checks_used"] += answer
        if credited:
            status[t] = "success"
        else:
            if reversal_ok:
                L.post(t, "IN_TRANSIT", "CUSTOMER", AMOUNT); status[t] = "reversed"
            else:
                status[t] = "reversed"; stats["reversal_lost"] += 1   # switch THINKS it's reversed, money still in transit

    before = summarise(L, shop_paid, status)
    after = None
    if design == "C":
        # Reconciliation: for every txn, compare the switch's status with what the ledgers actually show, and fix it.
        moved = defaultdict(lambda: defaultdict(int))
        for tx, acc, a in L.entries:
            moved[tx][acc] += a
        fixed = defaultdict(int)
        for tx, st in status.items():
            stuck = moved[tx]["IN_TRANSIT"]                    # rupees of this txn still in transit
            reached_shop = moved[tx]["SHOP"] > 0
            if reached_shop and st != "success":
                status[tx] = "success"; fixed["pending_but_shop_paid"] += 1
            elif stuck > 0:
                L.post(tx, "IN_TRANSIT", "CUSTOMER", stuck); status[tx] = "reversed"
                fixed["stuck_money_returned"] += 1
        after = summarise(L, shop_paid, status)
        after["fixed"] = dict(fixed)
    return {"design": design, "events": dict(stats), "before_reconciliation": before, "after_reconciliation": after}


def summarise(L, shop_paid, status):
    double = sum(1 for v in shop_paid.values() if v > AMOUNT)
    unpaid_shops = PAYMENTS - len([v for v in shop_paid.values() if v > 0])
    counts = defaultdict(int)
    for s in status.values():
        counts[s] += 1
    return {
        "shops_paid_twice": double, "rupees_paid_twice": double * AMOUNT,
        "money_stuck_in_transit_rupees": L.balance("IN_TRANSIT"),
        "payments_stuck": L.balance("IN_TRANSIT") // AMOUNT,
        "shops_never_paid": unpaid_shops,
        "switch_status_counts": dict(counts),
        "ledger_total_rupees": L.total(),
    }


def main():
    rng = random.Random(SEED)
    world = events(rng)
    results = {"machine": info(), "settings": {"payments": PAYMENTS, "amount_rupees": AMOUNT, "seed": SEED,
               "p_credit_lost": P_CREDIT_LOST, "p_reply_lost": P_REPLY_LOST, "p_check_or_reversal_lost": P_CHECK_LOST,
               "max_status_checks": MAX_CHECKS},
               "runs": [run(d, world) for d in "ABC"]}
    lines = []
    for r in results["runs"]:
        b = r["before_reconciliation"]
        lines.append(f"Design {r['design']}: timeouts {r['events'].get('timeouts', 0):,} | shops paid twice {b['shops_paid_twice']:,} "
                     f"(Rs {b['rupees_paid_twice']:,}) | payments stuck in transit {b['payments_stuck']:,} | "
                     f"pending {b['switch_status_counts'].get('pending', 0):,} | ledger total Rs {b['ledger_total_rupees']}")
        if r["after_reconciliation"]:
            a = r["after_reconciliation"]
            lines.append(f"   after reconciliation: shops paid twice {a['shops_paid_twice']:,} | stuck {a['payments_stuck']:,} | "
                         f"pending {a['switch_status_counts'].get('pending', 0):,} | fixed {a['fixed']} | ledger total Rs {a['ledger_total_rupees']}")
    text = "\n".join(lines)
    print(text)
    (HERE / "results-payment-switch.json").write_text(json.dumps(results, indent=2))
    (HERE / "run-payment-switch.log").write_text(text + "\n")


if __name__ == "__main__":
    main()
