import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import commerce as c
import genie
@patch.dict("os.environ", {"OPENAI_API_KEY": ""})
class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = c.DB_PATH
        c.DB_PATH = str(Path(self.tmp.name) / "test.sqlite")
        c.init_db()
        with c.db() as db:
            db.execute("CREATE TABLE genie_pending (user_id TEXT PRIMARY KEY, preview TEXT NOT NULL, stage INTEGER NOT NULL)")
        self.user = c.authenticate(c.create_user({"diet":"veg", "allergens":["peanut"], "city":"Bengaluru", "budget":10000}))
        self.dish = next(d for d in c.D.values() if c.R[d["restaurant_id"]]["is_open"] and c.R[d["restaurant_id"]]["city"].casefold() == "bengaluru" and c.allowed(d, self.user["profile"]))
        self.events = []
    def tearDown(self):
        c.DB_PATH = self.old
        self.tmp.cleanup()
    def test_add_preview_yes(self):
        genie.chat(self.user, "add " + self.dish["id"], [], self.events.append)
        self.assertTrue(genie.pending(self.user))
        self.assertEqual(c.view_cart(self.user)["items"][0]["id"], self.dish["id"])
        self.assertFalse(any(e.get("name") == "place_order" for e in self.events))
        genie.chat(self.user, "yes", [], self.events.append)
        self.assertTrue(any(e.get("name") == "place_order" for e in self.events))
    def test_constraint_not_silently_ignored(self):
        history = [{"role":"user", "content":"something spicy under 300, no peanuts"}]
        genie.chat(self.user, "add " + self.dish["id"], history, self.events.append)
        self.assertFalse(c.view_cart(self.user)["items"])
        self.assertTrue(any("cannot apply" in e.get("text", "") for e in self.events))
if __name__ == "__main__":
    unittest.main()
