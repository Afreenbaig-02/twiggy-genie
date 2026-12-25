"""Structured data shapes for the MCP tools (additional fields may be returned)."""
S = {"type": "string"}
N = {"type": "number"}
I = {"type": "integer"}
B = {"type": "boolean"}
def obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}
def arr(items):
    return {"type": "array", "items": items}
dish_props = {"id": S, "restaurant_id": S, "name": S, "veg_type": S, "jain_friendly": B, "spice_level": N, "allergens": arr(S), "price": N, "prep_minutes": I, "rating": N, "eta_minutes": I}
dish = obj(dish_props, ("id", "restaurant_id", "name", "veg_type", "price", "eta_minutes"))
item = obj({**dish_props, "quantity": I, "line_total": N}, ("id", "quantity", "line_total"))
restaurant_props = {"id": S, "name": S, "city": S, "cuisine": S, "rating": N, "is_open": B}
restaurant = obj(restaurant_props, ("id", "name", "city", "cuisine", "rating", "is_open"))
cart = obj({"items": arr(item), "total": N, "budget": N, "over_budget": B}, ("items", "total", "budget", "over_budget"))
order = obj({"order_id": S, "status": S, "total": N, "items": arr(item), "created": N}, ("order_id", "status"))
DATA = {
    "search_restaurants": arr(obj({**restaurant_props, "matching_dishes": arr(dish), "eta_minutes": I}, ("id", "name"))),
    "get_menu": obj({"restaurant": restaurant, "dishes": arr(dish)}, ("restaurant", "dishes")),
    "add_to_cart": cart,
    "view_cart": cart,
    "preview_order": obj({**cart["properties"], "confirmation_id": S, "expires_at": N, "high_value": B}, ("items", "total", "budget", "over_budget", "confirmation_id", "expires_at", "high_value")),
    "place_order": order,
    "track_order": order,
    "cancel_order": order,
}

