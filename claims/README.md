# Claims reconciliation with Python and SQLite

A claims feed can deliver the same snapshot twice or send a correction before the original. How much has been paid across all claims?

Each synthetic row contains a claim ID, revision number, line of business and cumulative paid amount in cents. Claim A arrives at revision 2 ($1,250) before revision 1 ($900). Only $1,250 belongs in the report for A.

## Run locally

From the repository root with Python 3.9+ and SQLite 3.24+ installed, run

```sh
cd claims
python3 pipeline.py
python3 -m unittest -v
```

No third-party packages or cloud account required.

| Line | Distinct claims | Paid |
| --- | ---: | ---: |
| Auto | 2 | $2,000.00 |
| Home | 1 | $3,200.00 |

## Design choices

- A primary key keeps one row per claim. The SQL upsert accepts only higher revisions, so replaying a batch leaves totals unchanged.
- Integer cents keep sums exact. A correction can reduce the paid amount.
- One transaction covers the batch. A negative amount rolls back earlier writes in that batch.

The example assumes immutable revisions and a single currency. It stores only current state in memory. A production audit trail would also retain raw events and flag conflicting copies of the same revision.

[Pipeline](pipeline.py) · [Tests](test_pipeline.py)
