import json, os, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import commerce as c
c.init_db()
S = {"type": "string"}
N = {"type": "number"}
I = {"type": "integer"}
B = {"type": "boolean"}
filters = {"query": S, "cuisine": S, "min_rating": N, "veg": B, "max_price": N, "max_eta": N, "min_spice": N, "max_spice": N}
def schema(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}
specs = {
    "search_restaurants": ("Search open restaurants and safe matching dishes in your city.", schema(filters)),
    "get_menu": ("Get the safe menu for a restaurant.", schema({"restaurant_id": S, **filters}, ["restaurant_id"])),
    "add_to_cart": ("Add a safe dish or set its quantity to zero to remove it.", schema({"dish_id": S, "quantity": I, "mode": {"type": "string", "enum": ["add", "set"]}}, ["dish_id"])),
    "view_cart": ("View your cart and total.", schema({})),
    "preview_order": ("Validate and preview the cart; returns an expiring confirmation id.", schema({})),
    "place_order": ("Place the previewed cart only after user confirmation. Above budget or 2000 requires explicit additional consent.", schema({"confirmation_id": S, "confirm_over_budget": B, "confirm_high_value": B}, ["confirmation_id"])),
    "track_order": ("Track your order.", schema({"order_id": S}, ["order_id"])),
    "cancel_order": ("Cancel an eligible order.", schema({"order_id": S}, ["order_id"]))
}
def run_tool(user, name, args):
    if name not in specs or not isinstance(args, dict): raise ValueError("Unknown tool or invalid arguments")
    s = specs[name][1]
    if set(args) - set(s["properties"]) or set(s["required"]) - set(args): raise ValueError("Invalid arguments")
    for k, v in args.items():
        t = s["properties"][k]["type"]
        valid = (t == "string" and isinstance(v, str)) or (t == "boolean" and type(v) is bool) or (t == "integer" and type(v) is int) or (t == "number" and type(v) in (int, float))
        if not valid or ("enum" in s["properties"][k] and v not in s["properties"][k]["enum"]): raise ValueError("Invalid argument: " + k)
    if name == "search_restaurants": return c.search_restaurants(user, args)
    if name == "get_menu": return c.get_menu(user, args["restaurant_id"], {k:v for k,v in args.items() if k != "restaurant_id"})
    return getattr(c, name)(user, **args)
def tool_list():
    result = []
    for name, (description, ins) in specs.items():
        data = {"type": "array", "items": {"type": "object"}} if name == "search_restaurants" else {"type": "object"}
        result.append({"name": name, "description": description, "inputSchema": ins, "outputSchema": schema({"data": data}, ["data"])})
    return result
def rpc(user, msg):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str): raise ValueError("Invalid JSON-RPC request")
    method, ident = msg["method"], msg.get("id")
    params = msg.get("params") or {}
    if not isinstance(params, dict): raise ValueError("Invalid params")
    if "id" not in msg: return None
    if method == "initialize":
        version = params.get("protocolVersion", "2025-03-26")
        if version not in ("2025-03-26", "2025-06-18", "2025-11-25"): version = "2025-03-26"
        value = {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "twiggy", "version": "0.1.0"}}
    elif method == "ping": value = {}
    elif method == "tools/list": value = {"tools": tool_list()}
    elif method == "tools/call":
        try:
            data = run_tool(user, params.get("name"), params.get("arguments", {}))
            value = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "structuredContent": {"data": data}, "isError": False}
        except (ValueError, TypeError) as e:
            value = {"content": [{"type": "text", "text": str(e)}], "isError": True}
    else: return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": ident, "result": value}
class Handler(BaseHTTPRequestHandler):
    def send(self, status, obj=None, extra=None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
    def user(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "): raise PermissionError()
        try: return c.authenticate(auth[7:])
        except ValueError: raise PermissionError()
    def do_GET(self):
        if self.path == "/api/profile":
            try: return self.send(200, self.user()["profile"])
            except PermissionError: return self.send(401, {"error": "Unauthorized"}, {"WWW-Authenticate": "Bearer"})
        self.send(405, {"error": "Method not allowed"})
    def do_POST(self):
        try:
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin and origin not in ("http://" + host, "https://" + host, os.getenv("TWIGGY_ORIGIN", "")): return self.send(403, {"error": "Origin denied"})
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1048576: raise ValueError("Invalid content length")
            payload = json.loads(self.rfile.read(length))
            path = self.path.split("?", 1)[0]
            if path == "/api/eval/token": return self.send(200, {"token": c.create_user(payload)})
            if path == "/api/signup":
                if not isinstance(payload, dict) or not payload.get("email") or not payload.get("password"): raise ValueError("Email and password required")
                return self.send(200, {"token": c.create_user(payload.get("profile"), payload["email"], payload["password"])})
            if path == "/api/login": return self.send(200, {"token": c.login(payload["email"], payload["password"])})
            user = self.user()
            if path == "/mcp":
                reply = rpc(user, payload)
                return self.send(202 if reply is None else 200, reply)
            if path.startswith("/api/"): return self.send(200, run_tool(user, path[5:], payload))
            return self.send(404, {"error": "Not found"})
        except PermissionError: return self.send(401, {"error": "Unauthorized"}, {"WWW-Authenticate": "Bearer"})
        except (ValueError, TypeError, KeyError) as e: return self.send(400, {"error": str(e)})
        except Exception:
            traceback.print_exc()
            return self.send(500, {"error": "Internal error"})
if __name__ == "__main__":
    ThreadingHTTPServer((os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000"))), Handler).serve_forever()
