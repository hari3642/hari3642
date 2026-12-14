# Rule Routing Engine (reusable skeleton)

**Purpose:** map any normalized category to a queue using immutable routing rules and an explicit priority order. This is a pure Python module with no network calls, database, customer-specific vocabulary, or dependencies outside the standard library.

## Try it
Requires Python 3.10+.

    cd prototypes/rule-routing-engine
    python demo.py
    python -m unittest discover -s tests -v

## Extend it
Import `RoutingRule` and `choose_queue` from `core.py`. Supply your own category vocabulary, queues, rule priorities and fallback queue. The reference application [support-ticket-triage](../../production-ready/support-ticket-triage/) contains a self-contained snapshot of this engine.

## Limitations
No machine learning, telephony, durable queue, background worker, or concurrency control. It only selects a destination based on explicit rules. Version changes should be tested against all consuming apps.

[MIT License](LICENSE).
