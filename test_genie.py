import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import commerce as c
import genie
@patch.dict('os.environ', {'OPENAI_API_KEY': 'test'})
class GenieFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = c.DB_PATH
        c.DB_PATH = str(Path(self.tmp.name) / "test.sqlite")
        c.init_db()
        with c.db() as db:
            db.execute("CREATE TABLE genie_pending (user_id TEXT PRIMARY KEY, preview TEXT NOT NULL, stage INTEGER NOT NULL)")
        profile = {"diet":"veg", "allergens":["peanut"], "city":"Bengaluru", "budget":10000}
        self.user = c.authenticate(c.create_user(profile))
        self.dish = next(d for d in c.D.values() if c.R[d["restaurant_id"]]["is_open"] and c.R[d["restaurant_id"]]["city"].casefold() == "bengaluru" and c.allowed(d, self.user["profile"]))
        self.events = []
    def tearDown(self):
        c.DB_PATH = self.old_db
        self.tmp.cleanup()
    def preview(self):
        c.add_to_cart(self.user, self.dish["id"])
        genie.preview(self.user, self.events.append)
    def order_events(self):
        return [e for e in self.events if e.get("name") == "place_order"]
    def test_preview_then_yes_places_once(self):
        self.preview()
        self.assertFalse(self.order_events())
        self.assertNotIn("confirmation_id", str(self.events))
        genie.chat(self.user, "yes", [], self.events.append)
        self.assertEqual(len(self.order_events()), 1)
        self.assertIsNone(genie.pending(self.user))
    def test_changed_cart_rejects_old_preview(self):
        self.preview()
        c.add_to_cart(self.user, self.dish["id"])
        genie.chat(self.user, "yes", [], self.events.append)
        self.assertFalse(self.order_events())
        self.assertIsNone(genie.pending(self.user))
    def test_high_value_needs_second_yes(self):
        with patch.dict(c.D, {self.dish["id"]: {**self.dish, "price":2001}}):
            self.preview()
            genie.chat(self.user, "yes", [], self.events.append)
            self.assertFalse(self.order_events())
            self.assertEqual(genie.pending(self.user)[1], 1)
            genie.chat(self.user, "yes", [], self.events.append)
            self.assertEqual(len(self.order_events()), 1)
    def test_model_cannot_place_directly(self):
        call = {"id":"bad", "type":"function", "function":{"name":"place_order", "arguments":"{}"}}
        responses = [{"role":"assistant", "content":None, "tool_calls":[call]}, {"role":"assistant", "content":"No order placed."}]
        with patch.object(genie, "model_call", side_effect=responses):
            genie.chat(self.user, "order now", [], self.events.append)
        self.assertTrue(any(e.get("result", {}).get("error") == "Tool not allowed" for e in self.events))
        with c.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 0)

