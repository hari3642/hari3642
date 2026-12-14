# Customer Support Ticket Triage API

**Specific problem:** a small e-commerce operations team receives tickets about returns, shipping and billing, and needs repeatable assignment to the correct internal queue.

**Status:** self-contained, runnable reference implementation with automated tests and container configuration. It is **not** security-audited, cloud-hosted, or certified for internet-facing production.

## Features

- POST /tickets accepts category, summary and optional external_id.
- GET /tickets/{id} fetches a saved ticket. GET /health is a public liveness check.
- Category-based queue assignment using a frozen copy of the reusable routing prototype.
- SQLite storage and repeat-request deduplication on external_id; conflicts return HTTP 409.
- API-key protection for ticket access, JSON payload size limits, safe SQL parameters.
- No third-party Python dependencies. No real customer data included.

## Local quick start (Python 3.10+)

From this directory set a strong key, then start the server:

    export APP_API_KEY='replace-this-with-a-long-random-secret'
    python app.py

PowerShell: `$env:APP_API_KEY="replace-this-with-a-long-random-secret"; python app.py`

In another terminal:

    curl -X POST http://127.0.0.1:8000/tickets -H "Content-Type: application/json" -H "X-API-Key: replace-this-with-a-long-random-secret" -d '{"category":"refund","summary":"Request a return","external_id":"demo-001"}'

Copy the returned id and request GET /tickets/ID with the same API key.

## Docker Compose (local only)

    cp .env.example .env
    # Edit .env to set a unique APP_API_KEY
    docker compose up --build

Compose binds only to 127.0.0.1, and persists SQLite under a named volume. Never commit .env.

## Tests

    python -m unittest discover -s tests -v

## Customer-specific customization

Adjust RULES in app.py, add categories, replace SQLite with managed storage when warranted, integrate a real helpdesk via a dedicated adapter, and define SLAs. For broader deployments add TLS termination, rate limiting, per-user authorization, retention/deletion policies, audit logging, backups, migrations, tracing, load tests and a security review. The API key is a single shared secret, **not** multi-tenant RBAC.

## Architectural lineage

Derived from the generic [rule-routing-engine](../../prototypes/rule-routing-engine/). The engine is deliberately included as routing_core.py so this project can run without the rest of the repository. Keep it synchronized through versioned upgrades rather than undocumented copying.

MIT-licensed source: [LICENSE](LICENSE).
