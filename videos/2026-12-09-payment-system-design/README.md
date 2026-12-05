# UPI System Design: What Happens When Your Payment Gets Stuck?

Video: (link added after upload)

In this lab you run a tiny mock UPI-style payment switch on your own laptop and watch what happens to the money when
replies get lost. 100,000 shop payments of Rs 500. Three designs see exactly the same lost messages:

| Design | What it does on a timeout |
|---|---|
| **A: pay again** | The app shows "failed" and the customer pays again (a brand-new payment). |
| **B: same ID + status check** | Ask the shop's bank about the *same* transaction ID (max 3 checks). Credited: success. Not credited: reverse the debit. No answer: "pending". |
| **C: B + reconciliation** | Later, compare the switch's log with the ledgers, transaction by transaction, and fix every mismatch. |

Money lives in a **double-entry ledger**: every move is two entries (one account down, one account up), never an edit.
Money that has left the customer but not reached the shop sits in an `IN_TRANSIT` account, so "stuck" money is always visible.

**This is a made-up world, not real UPI.** On purpose, far more messages get lost than in real life (3 in 100 payments time out,
and 1 in 10 status checks or reversal messages gets no answer), so the problems are easy to see. Real UPI also has its own
rules (RBI deadlines, NPCI status-check limits) that this lab doesn't model.

Only the Python standard library. Nothing to install.

## What's in `code/`

| File | What it does |
|---|---|
| `payment_switch.py` | Draws the fate of every message once (seed 7), then replays the same world for designs A, B and C, and checks the ledger. |
| `machine.py` | Records CPU, OS and Python version next to every result, so numbers can be traced. |

The script prints its results and writes `results-payment-switch.json` and `run-payment-switch.log` next to itself.

## Setup

You need Python 3.8 or newer (we used 3.15). Linux, macOS or Windows.

```bash
git clone https://github.com/StackTect/stacktect-labs.git
cd stacktect-labs/videos/2026-12-09-payment-system-design/code
python3 payment_switch.py      # under 1 s
```

## What to look for (100,000 payments, 2,987 timeouts)

| Design | Shops paid twice | Payments whose money is stuck in transit | Still "pending" |
|---|---|---|---|
| A: pay again | **1,441** (Rs 7,20,500) | **1,563** (Rs 7,81,500), nobody is even looking for it | 0 (the app said "failed") |
| B: same ID + status check | **0** | 171 (169 lost reversal messages + 2 never answered) | 4 |
| C: B + reconciliation | **0** | **0** | **0** |

- **A** turns every lost *reply* into a double payment (the first payment had worked), and every lost *request* into money that
  silently disappears from the customer, because the app guessed "failed".
- **B** removes double payments completely, because it asks about the same transaction instead of starting a new one.
  But messages still get lost: a few reversals never arrive, and a few payments never get an answer.
- **C** finds every one of those by matching the records: 171 stuck payments returned, 2 "pending" payments marked as paid.
- In every design the ledger adds up to Rs 0. Double entry doesn't stop mistakes; it makes every rupee traceable, which is
  what lets reconciliation find them.

Numbers are the same on every machine (fixed seed). Change `P_CREDIT_LOST`, `P_REPLY_LOST` or `P_CHECK_LOST` at the top of the
script to try other worlds.

## Results

`results/payment-switch-results.json` and `results/payment-switch-output.txt` (run 2026-12-01, AMD Ryzen 7 7735U, Python 3.15.2).

## Licence

Code: MIT. This guide and the results: CC BY 4.0.
