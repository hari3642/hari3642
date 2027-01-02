# Hari Krishna Paladugu

**Data Engineer · Python, PySpark, SQL, Databricks and AWS**

I build data pipelines for insurance and analytics teams. Much of my work involves keeping reports accurate when policies change, claims are revised, or source systems move to a new platform.

## [Pulse · Local AI dashboard](https://github.com/hari3642/hari3642/tree/main/prototypes/pulse)

| Local jobs completed | Estimated cloud tokens saved |
| ---: | ---: |
| <!-- pulse-jobs -->12<!-- /pulse-jobs --> | <!-- pulse-count -->2,401<!-- /pulse-count --> |

I count each successful task I run through Pulse in place of a cloud request. The token estimate adds local input and output tokens. Pulse syncs both totals to GitHub after successful jobs when connected. It excludes benchmarks and failed requests.

## Forward Deployed Engineering Portfolio

I am building reusable engineering foundations and turning them into independently runnable, customer-specific software.

- **[Prototypes / skeleton models](prototypes/):** generic, extensible foundations with clearly documented limitations.
- **[Problem-specific solutions](production-ready/):** standalone, downloadable applications with setup, tests and deployment instructions.
- **[Rule routing skeleton](prototypes/rule-routing-engine/):** functional, tested, dependency-free base engine.
- **[Customer support ticket triage API](production-ready/support-ticket-triage/):** self-contained Python HTTP API with SQLite persistence, API-key protection, Docker Compose, idempotency and CI. **Runnable reference, not yet internet-production certified.**
- [Promotion and release criteria](docs/promotion-checklist.md).

**Approach:** customer problem → reusable core → domain-specific solution → testing → deployment and operational feedback.

## Featured project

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
