# Reusable foundations

These are **domain-neutral, usable skeletons**, not half-built customer applications.

| Foundation | Capability | Status |
| --- | --- | --- |
| [rule-routing-engine](rule-routing-engine/) | Deterministic routing with configurable priorities | Working; tested |
| [event-ingestion](event-ingestion/) | Idempotent event ingestion interfaces | Design only |
| [document-workflow](document-workflow/) | Human-in-the-loop document workflows | Design only |
| [etl-framework](etl-framework/) | Incremental ETL and data quality architecture | Design only |

Each mature foundation should eventually be published as a separate GitHub template repository with its own versioning. Skeletons must document their extension points, limitations, expected inputs, and tests. No customer credentials or datasets are included.
