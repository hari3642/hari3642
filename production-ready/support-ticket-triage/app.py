"""Local HTTP API for a specific e-commerce support ticket triage problem.

Python standard library only. Designed as a deployable reference, not an
Internet-facing production service without additional controls.
"""
import hmac
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sqlite3
import time
import uuid

from routing_core import RoutingRule, choose_queue

RULES = (
    RoutingRule("returns", "returns-team", frozenset({"refund", "return", "exchange"}), 10),
    RoutingRule("shipping", "fulfillment-team", frozenset({"shipping", "delivery", "tracking"}), 20),
    RoutingRule("billing", "billing-team", frozenset({"billing", "invoice", "payment"}), 30),
)
MAX_BYTES = 8192

class TicketConflict(Exception):
    pass

def connect(db_path):
    connection = sqlite3.connect(str(db_path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 10000")
    connection.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY,
        external_id TEXT UNIQUE,
        category TEXT NOT NULL,
        summary TEXT NOT NULL,
        queue TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )""")
    return connection

def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    category, summary, external_id = (payload.get(k) for k in ("category", "summary", "external_id"))
    if not isinstance(category, str) or not 1 <= len(category.strip()) <= 40:
        raise ValueError("category must contain 1-40 characters")
    if not isinstance(summary, str) or not 1 <= len(summary.strip()) <= 500:
        raise ValueError("summary must contain 1-500 characters")
    if external_id is not None and (not isinstance(external_id, str) or not 1 <= len(external_id) <= 100):
        raise ValueError("external_id must contain 1-100 characters")
    return category.strip().casefold(), summary.strip(), external_id

def create_ticket(db_path, payload):
    category, summary, external_id = validate(payload)
    queue = choose_queue(category, RULES)
    with connect(db_path) as conn:
        if external_id is not None:
            old = conn.execute("SELECT * FROM tickets WHERE external_id = ?", (external_id,)).fetchone()
            if old:
                if old["category"] != category or old["summary"] != summary:
                    raise TicketConflict("external_id already used with different data")
                return dict(old), False
        ticket = {
            "id": str(uuid.uuid4()), "external_id": external_id,
            "category": category, "summary": summary, "queue": queue,
            "created_at": int(time.time())
        }
        try:
            conn.execute(
                "INSERT INTO tickets(id, external_id, category, summary, queue, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                tuple(ticket[k] for k in ("id", "external_id", "category", "summary", "queue", "created_at"))
            )
        except sqlite3.IntegrityError:
            # A concurrent identical request may win the UNIQUE constraint race.
            old = conn.execute("SELECT * FROM tickets WHERE external_id = ?", (external_id,)).fetchone()
            if old and old["category"] == category and old["summary"] == summary:
                return dict(old), False
            raise TicketConflict("external_id already used with different data")
        return ticket, True

def get_ticket(db_path, ticket_id):
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return dict(row) if row else None

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data):
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def authorized(self):
        actual = self.headers.get("X-API-Key", "")
        if not hmac.compare_digest(actual, self.server.api_key):
            self.respond(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self):
        if self.path == "/health":
            return self.respond(200, {"status": "ok"})
        if not self.authorized():
            return
        if self.path.startswith("/tickets/") and "/" not in self.path[len("/tickets/"):]:
            record = get_ticket(self.server.db_path, self.path[len("/tickets/"):])
            return self.respond(200, record) if record else self.respond(404, {"error": "not found"})
        self.respond(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/tickets":
            return self.respond(404, {"error": "not found"})
        if not self.authorized():
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BYTES:
                return self.respond(413, {"error": "request body must be 1-8192 bytes"})
            payload = json.loads(self.rfile.read(size))
            ticket, created = create_ticket(self.server.db_path, payload)
            self.respond(201 if created else 200, ticket)
        except (ValueError, json.JSONDecodeError) as exc:
            self.respond(400, {"error": str(exc)})
        except TicketConflict as exc:
            self.respond(409, {"error": str(exc)})

    def log_message(self, fmt, *args):
        logging.info("%s %s", self.client_address[0], fmt % args)

def main():
    secret = os.environ.get("APP_API_KEY", "")
    if len(secret) < 16:
        raise SystemExit("Set APP_API_KEY to a unique, random secret of at least 16 characters")
    port = int(os.environ.get("PORT", "8000"))
    db_path = os.environ.get("TICKET_DB", "data/tickets.sqlite3")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    connect(db_path).close()
    logging.basicConfig(level=logging.INFO)
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.api_key = secret
    server.db_path = db_path
    print(f"Ticket triage listening on port {port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
