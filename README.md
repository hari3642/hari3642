# Hari Krishna Paladugu

**Data Engineer | Forward Deployed Engineering Portfolio**

I build data pipelines for insurance and analytics teams. My work focuses on keeping reports accurate when policies change, claims are revised, or source systems move to a new platform.

## Two ways to explore my work

| Folder | What you'll find | Start here |
| --- | --- | --- |
| [Prototypes](prototypes/) | Reusable components and design sketches, each labeled by maturity | [Rule routing engine](prototypes/rule-routing-engine/) |
| [Production-ready projects](production-ready/) | Standalone applications with setup instructions, tests, and deployment guidance | [Support ticket triage API](production-ready/support-ticket-triage/) |

## From prototype to application

**How can a support team route a ticket consistently when a client retries a request?**

The [Python prototype](prototypes/rule-routing-engine/) uses configurable priorities to decide which rule wins. The [e-commerce support API](production-ready/support-ticket-triage/) applies that logic to returns, shipping, and billing tickets. It stores assignments in SQLite so a retry with the same external ID and matching data can reuse the existing ticket. Conflicting data returns HTTP 409.

**Try it locally.** Follow the [quick start](production-ready/support-ticket-triage/), submit the same ticket twice with an external ID, then change its summary and resubmit. Check which requests return the same ticket and which trigger a conflict.

**Deployment status.** The API is a runnable reference with automated tests and Docker Compose configuration. It has not been security-audited or deployed to a public cloud. See the [release checklist](docs/promotion-checklist.md) for how I assess readiness.

## Insurance data engineering

### [Claims reconciliation with Python and SQL](https://github.com/hari3642/hari3642/tree/main/claims)

What happens when a claim correction arrives before the original record? This runnable example uses synthetic data and SQLite to keep the latest revision of each claim and calculate paid totals by line of business. Three tests cover replay, corrections and transaction rollback.

[Read the code](https://github.com/hari3642/hari3642/blob/main/claims/pipeline.py) · [Explore the tests](https://github.com/hari3642/hari3642/blob/main/claims/test_pipeline.py)

## Selected professional work

- **Data platform migration** — Migrated workloads from Amazon Redshift to Delta Lake on Databricks. Automated incremental loads with PySpark and tracked changes using watermarks.
- **Insurance reporting** — Mapped Guidewire PolicyCenter transactions into reporting models and linked policy and claims data for underwriting teams.
- **Reinsurance analytics** — Built reporting for ceded premiums and recoverables and automated recurring bordereaux reports.

## Tools I use

| Area | Tools |
| --- | --- |
| Data engineering | Python, SQL, PySpark, Databricks, Delta Lake |
| Cloud and orchestration | Amazon S3, AWS Glue, Redshift, Airflow |
| Analytics and modeling | Snowflake, Power BI, Tableau, pandas, scikit-learn |

## Certifications

Databricks Certified Data Engineer Associate · AWS Certified Cloud Practitioner
