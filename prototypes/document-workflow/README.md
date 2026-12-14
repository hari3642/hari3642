# Document Workflow Framework — design-stage foundation

**Generic goal:** upload documents, validate metadata, process a configurable state machine, queue manual approvals, and record an auditable decision.

Planned ports: `DocumentStore`, `ExtractionAdapter`, `ReviewPolicy`, `AuditLog`. Production work must address access control, retention, upload scanning, and privacy.

**Potential specialized product:** insurance claims intake with human review. No live extraction or claims integration exists yet.
