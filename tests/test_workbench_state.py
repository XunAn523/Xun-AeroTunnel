"""Exercise the live schema inside a transaction that always rolls back."""
import time
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from app import server, store


@unittest.skipUnless(server.PG, "PostgreSQL required")
class WorkbenchState(unittest.TestCase):
    def test_round_trip_and_conflict(self):
        class Abort(Exception):
            pass

        with self.assertRaises(Abort):
            with store.sql(True) as conn:
                row = conn.execute("select id from conversation limit 1 for update").fetchone()
                if not row:
                    self.skipTest("No conversations")
                chat_id = row[0]
                before = server.workspace_state(chat_id)
                state = dict(draft={}, tool="parts", stamp=max(before.get("stamp", 0)+1, int(time.time()*1000)))
                with patch.object(store, "sql", lambda *args: nullcontext(conn)):
                    self.assertTrue(server.save_workspace_state(chat_id, state)["saved"])
                    self.assertEqual(store.get("workbench_state", chat_id, conn), state)
                    with self.assertRaises(server.HTTPException) as caught:
                        server.save_workspace_state(chat_id, {**state, "stamp": 1})
                    self.assertEqual(caught.exception.status_code, 409)
                raise Abort()
        self.assertEqual(server.workspace_state(chat_id), before)

    def test_invalid_payloads(self):
        for extra in ({"token": "unused"}, {"stamp": 0}, {"draft": []}, {"draft": {"x": float("nan")}},
                      {"camera": "a"*120001}):
            with self.subTest(fields=list(extra)):
                with self.assertRaises(server.HTTPException) as caught:
                    server.save_workspace_state("unused", {"stamp": 1, "draft": {}, **extra})
                self.assertEqual(caught.exception.status_code, 422)
