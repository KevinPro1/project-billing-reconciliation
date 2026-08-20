# Project Billing Reconciliation

A three-way billing reconciliation built on synthetic data that models how an
engineering consulting firm invoices its municipal clients.

**Everything here is generated.** No real client, employee, or financial record is
used. `gen_sources.py` builds the source files; `reconcile.py` reads them and finds the
errors. Both are included so the logic can be checked rather than taken on faith.

## The problem

A consulting firm bills clients for work performed. Three records have to agree before an
invoice is right:

- `time_entries.csv` — hours actually worked, by employee, project, task, and period
- `rate_table.csv` — the rate each labor category is supposed to bill at, per contract
- `invoice_lines.csv` — what actually went out the door to the client

When they disagree the firm either leaves money on the table, or bills for something it
can't back up. Two more places money goes missing: duplicate subconsultant invoices
(`subconsultant_invoices.csv`) and projects billing past their not-to-exceed ceiling
(`projects.csv`).

I seeded errors into the generated data, then wrote the reconciliation separately. The
reconciliation script has no knowledge of where they were planted — it finds them or it
doesn't.

## The six checks

1. Duplicate invoice lines — same hours, same rate, same period
2. Billable hours logged but never invoiced
3. Hours invoiced above hours logged
4. Billed rate against the contract rate table
5. Duplicate subconsultant invoices
6. Cumulative billing against the contract ceiling

Tolerances are 0.05 hours and $1.00. Without them, rounding noise floods the exception
list and nobody reads it.

One detail worth mentioning: when a duplicate invoice line is already flagged, check 3
skips that project-period-category, otherwise the same error gets counted twice with two
different labels.

## What it found

60 exceptions, $186,864 in total exposure.

- $82,160 under-billed — revenue earned but never invoiced
- $104,704 over-billed — refund and dispute risk

By dollar value: unbilled hours ($73.5K, 20 items), duplicate subconsultant invoices
($38.1K, 6), contract ceiling overrun ($24.7K, 1), duplicate invoice lines ($23.5K, 7),
rate mismatches ($18.6K, 14), hours over-billed ($8.4K, 12).

The largest category is the quiet one. Nobody complains about work that was never billed,
which is exactly why it accumulates.

## Running it

```
python gen_sources.py     # writes the five source files
python reconcile.py       # writes the three output files, prints the summary
```

Standard library only. Same seed, same numbers.

## Files

Sources: `projects.csv`, `rate_table.csv`, `time_entries.csv`, `invoice_lines.csv`,
`subconsultant_invoices.csv`

Outputs: `reconciliation_exceptions.csv` (every exception with a dollar impact and a
plain-language detail line a project manager can act on), `contract_ceiling_status.csv`
(budget burn per project), `monthly_summary.csv`

## Dashboard

Tableau Public — built on the exception and ceiling files. Filters by practice area,
project manager, and exception type, since a PM only wants to see their own projects.

[link]
