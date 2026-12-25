"""Twiggy commerce domain: persistent user isolation and server-side guards."""
import hashlib, hmac, json, math, os, secrets, sqlite3, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "twiggy_genie_v1"
RESTAURANTS = json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))
DISHES = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))
R = {r["id"]: r for r in RESTAURANTS}
D = {d["id"]: d for d in DISHES}
DB_PATH = os.environ.get("DATABASE_PATH", str(ROOT / "twiggy.sqlite"))
CITIES = {"bengaluru": (12.9716, 77.5946), "mumbai": (19.076, 72.8777), "delhi": (28.6139, 77.209), "hyderabad": (17.385, 78.4867), "chennai": (13.0827, 80.2707), "pune": (18.5204, 73.8567)}
class ClosingConnection(sqlite3.Connection):
    def __exit__(self, typ, value, tb):
        try:
            return super().__exit__(typ, value, tb)
        finally:
            self.close()

def db():
    con = sqlite3.connect(DB_PATH, timeout=10, factory=ClosingConnection)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con
def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT, profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS cart(user_id TEXT NOT NULL REFERENCES users(id), dish_id TEXT NOT NULL, quantity INTEGER NOT NULL, PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, digest TEXT NOT NULL, total INTEGER NOT NULL, expires REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, items TEXT NOT NULL, total INTEGER NOT NULL, created REAL NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0);
        """)
def fail(message):
    raise ValueError(message)
def normal_allergen(value):
    x = str(value).strip().casefold().replace("-", "").replace(" ", "")
    aliases = {"peanuts":"peanut", "groundnut":"peanut", "groundnuts":"peanut", "eggs":"egg", "milk":"dairy", "treenuts":"nuts", "nut":"nuts", "soybean":"soy", "soybeans":"soy", "wheat":"gluten"}
    return aliases.get(x, x)
def profile_input(p):
    if not isinstance(p, dict): fail("Profile must be an object")
    diet = str(p.get("diet", "")).lower().replace("-", "")
    if diet not in ("veg", "jain", "eggetarian", "nonveg"): fail("Invalid diet")
    city = str(p.get("city", "")).strip()
    if city.casefold() not in CITIES: fail("Unsupported city")
    allergens = p.get("allergens", [])
    if not isinstance(allergens, list) or len(allergens) > 40 or any(not isinstance(x, str) or not x.strip() for x in allergens): fail("Invalid allergens")
    budget = p.get("budget", 500)
    if isinstance(budget, bool) or not isinstance(budget, int) or not 0 <= budget <= 1000000: fail("Invalid budget")
    lat, lng = p.get("lat"), p.get("lng")
    if (lat is None) != (lng is None): fail("Provide both coordinates")
    if lat is not None and (not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or not -90 <= lat <= 90 or not -180 <= lng <= 180): fail("Invalid coordinates")
    return {"diet": diet, "city": city, "allergens": sorted(set(normal_allergen(x) for x in allergens)), "budget": budget, "address": str(p.get("address", ""))[:500], "lat": lat, "lng": lng}
def password_hash(password, salt=None):
    if not isinstance(password, str) or len(password) < 8 or len(password) > 1024: fail("Password must be 8-1024 characters")
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 310000).hex()
def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()
def create_user(profile, email=None, password=None):
    profile = profile_input(profile)
    uid, token = secrets.token_urlsafe(18), secrets.token_urlsafe(32)
    pw = password_hash(password) if email is not None else None
    if email is not None:
        email = str(email).strip().casefold()
        if "@" not in email or len(email) > 254: fail("Invalid email")
    with db() as c:
        c.execute("INSERT INTO users VALUES(?,?,?,?)", (uid, email, pw, json.dumps(profile)))
        c.execute("INSERT INTO tokens VALUES(?,?)", (token_hash(token), uid))
    return token
def login(email, password):
    with db() as c:
        u = c.execute("SELECT * FROM users WHERE email=?", (str(email).strip().casefold(),)).fetchone()
        if not u or not u["password"]: fail("Invalid credentials")
        try: candidate = password_hash(password, u["password"].split(":")[0])
        except (ValueError, TypeError): fail("Invalid credentials")
        if not hmac.compare_digest(candidate, u["password"]): fail("Invalid credentials")
        token = secrets.token_urlsafe(32)
        c.execute("INSERT INTO tokens VALUES(?,?)", (token_hash(token), u["id"]))
        return token
def authenticate(token):
    if not isinstance(token, str) or len(token) > 256: fail("Unauthorized")
    with db() as c:
        u = c.execute("SELECT users.* FROM users JOIN tokens ON users.id=tokens.user_id WHERE tokens.hash=?", (token_hash(token),)).fetchone()
    if not u: fail("Unauthorized")
    return {"id": u["id"], "profile": json.loads(u["profile"])}
def allowed(d, profile):
    kind = d.get("veg_type")
    diet = profile["diet"]
    if diet == "jain" and (kind != "veg" or not d.get("jain_friendly")): return False
    if diet == "veg" and kind != "veg": return False
    if diet == "eggetarian" and kind not in ("veg", "egg"): return False
    if kind not in ("veg", "egg", "nonveg"): return False
    return not set(profile["allergens"]).intersection(normal_allergen(a) for a in d.get("allergens", []))
def eta(restaurant, dish, profile):
    a, b = (profile["lat"], profile["lng"]) if profile["lat"] is not None else CITIES[profile["city"].casefold()]
    lat1, lon1, lat2, lon2 = map(math.radians, (a, b, restaurant["lat"], restaurant["lng"]))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    km = 12742 * math.asin(min(1, math.sqrt(h)))
    return math.ceil(dish["prep_minutes"] + 4 * km)
def dish_view(d, restaurant, profile):
    return {**d, "eta_minutes": eta(restaurant, d, profile)}
def matches(d, r, p, filters):
    if not allowed(d, p): return False
    if filters.get("veg") is True and d["veg_type"] != "veg": return False
    if filters.get("max_price") is not None and d["price"] > filters["max_price"]: return False
    if filters.get("max_eta") is not None and eta(r, d, p) > filters["max_eta"]: return False
    if filters.get("min_spice") is not None and d["spice_level"] < filters["min_spice"]: return False
    if filters.get("max_spice") is not None and d["spice_level"] > filters["max_spice"]: return False
    return True
def rest_view(r):
    return {k: r[k] for k in ("id", "name", "city", "cuisine", "rating", "open_hours", "is_open", "price_band")}
def search_restaurants(user, filters=None):
    p, f = user["profile"], filters or {}
    q = str(f.get("query") or "").strip().casefold()
    out = []
    for r in RESTAURANTS:
        if r["city"].casefold() != p["city"].casefold() or not r["is_open"]: continue
        if f.get("cuisine") and str(f["cuisine"]).casefold() not in r["cuisine"].casefold(): continue
        if f.get("min_rating") is not None and r["rating"] < f["min_rating"]: continue
        qrest = q in r["name"].casefold() or q in r["cuisine"].casefold()
        items = []
        for d in DISHES:
            if d["restaurant_id"] != r["id"] or not matches(d, r, p, f): continue
            if q and not qrest and q not in d["name"].casefold(): continue
            items.append(dish_view(d, r, p))
        if items:
            out.append({**rest_view(r), "matching_dishes": items[:5], "eta_minutes": min(x["eta_minutes"] for x in items)})
    return sorted(out, key=lambda x: (-x["rating"], x["eta_minutes"]))[:50]
def get_menu(user, restaurant_id, filters=None):
    r = R.get(restaurant_id)
    if not r or r["city"].casefold() != user["profile"]["city"].casefold(): raise ValueError("Restaurant not found")
    return {"restaurant": rest_view(r), "dishes": [dish_view(d, r, user["profile"]) for d in DISHES if d["restaurant_id"] == restaurant_id and matches(d, r, user["profile"], filters or {})]}

def snapshot(c, user, validate=False):
    rows = c.execute("SELECT dish_id,quantity FROM cart WHERE user_id=? ORDER BY dish_id", (user["id"],)).fetchall()
    items = []
    for row in rows:
        d = D.get(row["dish_id"])
        if not d: fail("Unknown dish in cart")
        r = R[d["restaurant_id"]]
        if validate and (not r["is_open"] or r["city"].casefold() != user["profile"]["city"].casefold() or not allowed(d, user["profile"])): fail("Cart contains an unavailable or unsafe dish")
        items.append({**dish_view(d, r, user["profile"]), "quantity": row["quantity"], "line_total": d["price"] * row["quantity"]})
    total = sum(x["line_total"] for x in items)
    return {"items": items, "total": total, "budget": user["profile"]["budget"], "over_budget": total > user["profile"]["budget"]}
def view_cart(user):
    with db() as c: return snapshot(c, user)
def add_to_cart(user, dish_id, quantity=1, mode="add"):
    if mode not in ("add", "set") or type(quantity) is not int or quantity < 0 or quantity > 50 or (mode == "add" and quantity == 0): fail("Invalid quantity or mode")
    d = D.get(dish_id)
    if not d: fail("Dish not found")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        user = current_user(c, user)
        if mode == "set" and quantity == 0:
            c.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?", (user["id"], dish_id))
            return snapshot(c, user)
        r = R[d["restaurant_id"]]
        if not r["is_open"] or r["city"].casefold() != user["profile"]["city"].casefold(): fail("Restaurant is unavailable")
        if not allowed(d, user["profile"]): fail("Dish conflicts with diet or allergens")
        rows = c.execute("SELECT dish_id,quantity FROM cart WHERE user_id=?", (user["id"],)).fetchall()
        if any(D[x["dish_id"]]["restaurant_id"] != d["restaurant_id"] for x in rows): fail("Cart must contain one restaurant; remove existing items first")
        old = next((x["quantity"] for x in rows if x["dish_id"] == dish_id), 0)
        n = quantity + old if mode == "add" else quantity
        if n > 50: fail("Quantity exceeds limit")
        c.execute("INSERT OR REPLACE INTO cart VALUES(?,?,?)", (user["id"], dish_id, n))
        return snapshot(c, user)
def current_user(c, user):
    row = c.execute("SELECT profile FROM users WHERE id=?", (user["id"],)).fetchone()
    if not row: fail("Unauthorized")
    return {"id": user["id"], "profile": json.loads(row["profile"])}
def cart_digest(cart, user):
    data = {"items": [(x["id"], x["quantity"], x["price"]) for x in cart["items"]], "profile": user["profile"]}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
def preview_order(user):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        user = current_user(c, user)
        cart = snapshot(c, user, True)
        if not cart["items"]: fail("Cart is empty")
        cid, expires = secrets.token_urlsafe(24), time.time() + 300
        c.execute("INSERT INTO previews(id,user_id,digest,total,expires) VALUES(?,?,?,?,?)", (cid, user["id"], cart_digest(cart, user), cart["total"], expires))
        return {**cart, "confirmation_id": cid, "expires_at": expires, "high_value": cart["total"] > 2000}
def place_order(user, confirmation_id, confirm_over_budget=False, confirm_high_value=False):
    if not isinstance(confirmation_id, str) or len(confirmation_id) > 256: fail("Invalid confirmation")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        user = current_user(c, user)
        cart = snapshot(c, user, True)
        p = c.execute("SELECT * FROM previews WHERE id=? AND user_id=?", (confirmation_id, user["id"])).fetchone()
        if not p or p["used"] or p["expires"] <= time.time(): fail("Confirmation missing, expired or used")
        if p["digest"] != cart_digest(cart, user) or p["total"] != cart["total"]: fail("Cart or profile changed; preview again")
        if cart["over_budget"] and confirm_over_budget is not True: fail("Confirm the amount above your budget")
        if cart["total"] > 2000 and confirm_high_value is not  True: fail("Confirm again: total exceeds 2000")
        oid, now = secrets.token_urlsafe(18), time.time()
        c.execute("INSERT INTO orders(id,user_id,items,total,created) VALUES(?,?,?,?,?)", (oid, user["id"], json.dumps(cart["items"]), cart["total"], now))
        c.execute("UPDATE previews SET used=1 WHERE id=?", (confirmation_id,))
        c.execute("DELETE FROM cart WHERE user_id=?", (user["id"],))
        return {"order_id": oid, "status": "PLACED", "total": cart["total"]}
def order_status(row):
    if row["cancelled"]: return "CANCELLED"
    stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    return stages[min(4, max(0, int((time.time() - row["created"]) // 30)))]
def track_order(user, order_id):
    with db() as c:
        row = c.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, user["id"])).fetchone()
        if not row: fail("Order not found")
        return {"order_id": row["id"], "status": order_status(row), "items": json.loads(row["items"]), "total": row["total"], "created": row["created"]}
def cancel_order(user, order_id):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        user = current_user(c, user)
        row = c.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, user["id"])).fetchone()
        if not row: fail("Order not found")
        if order_status(row) not in ("PLACED", "ACCEPTED"): fail("Order can no longer be cancelled")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?", (order_id, user["id"]))
        return {"order_id": order_id, "status": "CANCELLED"}

