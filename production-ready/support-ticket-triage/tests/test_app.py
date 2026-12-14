import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib import request, error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Handler, ThreadingHTTPServer, TicketConflict, create_ticket, get_ticket

class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "tickets.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_route_and_read(self):
        created, fresh = create_ticket(self.db, {"category": "refund", "summary": "Need refund", "external_id": "e1"})
        self.assertTrue(fresh)
        self.assertEqual(created["queue"], "returns-team")
        self.assertEqual(get_ticket(self.db, created["id"])["summary"], "Need refund")

    def test_idempotent(self):
        payload = {"category": "tracking", "summary": "Where is it?", "external_id": "same"}
        a, first = create_ticket(self.db, payload)
        b, second = create_ticket(self.db, payload)
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(a["id"], b["id"])

    def test_conflict(self):
        create_ticket(self.db, {"category": "refund", "summary": "First", "external_id": "same"})
        with self.assertRaises(TicketConflict):
            create_ticket(self.db, {"category": "refund", "summary": "Different", "external_id": "same"})

    def test_validation_and_fallback(self):
        with self.assertRaises(ValueError):
            create_ticket(self.db, {"category": "", "summary": "test"})
        t, _ = create_ticket(self.db, {"category": "other", "summary": "Question"})
        self.assertEqual(t["queue"], "general")

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.api_key = "test-key-long-enough"
        self.server.db_path = Path(self.tmp.name) / "http.db"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tmp.cleanup()

    def test_health_and_auth(self):
        with request.urlopen(self.url + "/health") as res:
            self.assertEqual(json.load(res)["status"], "ok")
        with self.assertRaises(error.HTTPError) as caught:
            request.urlopen(self.url + "/tickets/123")
        self.assertEqual(caught.exception.code, 401)

    def test_post_and_get(self):
        data = json.dumps({"category": "billing", "summary": "Invoice issue"}).encode()
        req = request.Request(self.url + "/tickets", data=data, headers={
            "X-API-Key": "test-key-long-enough", "Content-Type": "application/json"
        }, method="POST")
        with request.urlopen(req) as res:
            self.assertEqual(res.status, 201)
            ticket = json.load(res)
        self.assertEqual(ticket["queue"], "billing-team")
        req = request.Request(self.url + "/tickets/" + ticket["id"], headers={"X-API-Key": "test-key-long-enough"})
        with request.urlopen(req) as res:
            self.assertEqual(json.load(res)["id"], ticket["id"])

if __name__ == "__main__":
    unittest.main()
