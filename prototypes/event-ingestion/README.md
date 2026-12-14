# Event Ingestion Framework — design-stage foundation

**Generic goal:** accept structured events from authorized sources, validate schemas, deduplicate by event ID, checkpoint offsets, and retry transient failures.

Planned ports: `SourceAdapter`, `EventValidator`, `DedupStore`, `SinkAdapter`. A functional release will require connector implementations, backpressure controls, local fixtures, and tests.

**Potential specialized product:** storm-event intelligence powered by authorized public weather data. No scraper or live NOAA integration has been implemented yet.
