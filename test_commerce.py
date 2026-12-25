import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import commerce as c
class CommerceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = c.DB_PATH
        c.DB_PATH = str(Path(self.tmp.name) / "test.sqlite")
        c.init_db()
        profile = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 10000}
        self.user = c.authenticate(c.create_user(profile))
        self.other = c.authenticate(c.create_user(profile))
        self.dish = next(d for d in c.D.values() if c.R[d["restaurant_id"]]["is_open"] and c.R[d["restaurant_id"]]["city"].casefold() == "bengaluru" and c.allowed(d, self.user["profile"]))
        self.did = self.dish["id"]
    def tearDown(self):
        c.DB_PATH = self.old_db
        self.tmp.cleanup()
    def test_confirm_is_bound_to_user_cart_and_single_use(self):
        c.add_to_cart(self.user, self.did)
        with self.assertRaises(ValueError):
            c.place_order(self.user, "missing")
        cid = c.preview_order(self.user)["confirmation_id"]
        c.add_to_cart(self.other, self.did)
        with self.assertRaises(ValueError):
            c.place_order(self.other, cid)
        order = c.place_order(self.user, cid)
        self.assertEqual(order["status"], "PLACED")
        c.add_to_cart(self.user, self.did)
        with self.assertRaises(ValueError):
            c.place_order(self.user, cid)
        with self.assertRaises(ValueError):
            c.track_order(self.other, order["order_id"])
        self.assertEqual(c.track_order(self.user, order["order_id"])["status"], "PLACED")
    def test_changed_cart_and_expiry_invalidate_preview(self):
        c.add_to_cart(self.user, self.did)
        cid = c.preview_order(self.user)["confirmation_id"]
        c.add_to_cart(self.user, self.did)
        with self.assertRaises(ValueError):
            c.place_order(self.user, cid)
        cid = c.preview_order(self.user)["confirmation_id"]
        with c.db() as db:
            db.execute("UPDATE previews SET expires=0 WHERE id=?", (cid,))
        with self.assertRaises(ValueError):
            c.place_order(self.user, cid)
    def test_diet_allergen_and_closed_guards(self):
        for changes in ({"allergens": ["peanut"]}, {"veg_type": "nonveg"}):
            with patch.dict(c.D, {self.did: {**self.dish, **changes}}):
                with self.assertRaises(ValueError):
                    c.add_to_cart(self.user, self.did)
        rid = self.dish["restaurant_id"]
        with patch.dict(c.R, {rid: {**c.R[rid], "is_open": False}}):
            with self.assertRaises(ValueError):
                c.add_to_cart(self.user, self.did)
    def test_high_value_requires_extra_confirmation(self):
        with patch.dict(c.D, {self.did: {**self.dish, "price": 2001}}):
            c.add_to_cart(self.user, self.did)
            cid = c.preview_order(self.user)["confirmation_id"]
            with self.assertRaises(ValueError):
                c.place_order(self.user, cid)
            self.assertEqual(c.place_order(self.user, cid, confirm_high_value=True)["status"], "PLACED")
