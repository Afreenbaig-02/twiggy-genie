"""Restricted offline chat: explicit commands only, never infer constraints."""
import re
import server as s
def chat(user, message, history, emit, preview):
    def reply(value):
        emit({"type": "reply", "text": value})
    def call(name, args):
        result = s.run_tool(user, name, args)
        emit({"type": "tool", "name": name, "result": result})
        return result
    text = message.strip()
    try:
        m = re.fullmatch(r"search\s+(.{1,80})", text, re.I)
        if m:
            rows = call("search_restaurants", {"query": m.group(1)})
            dishes = [d for r in rows for d in r["matching_dishes"]][:6]
            if not dishes:
                reply("No matches. What dish or cuisine should I search for?")
                return
            reply("Matches:\n" + "\n".join(f'{d["id"]}: {d["name"]} - Rs {d["price"]}, {d["eta_minutes"]} min' for d in dishes) + "\nSay add D0001 using an ID above.")
            return
        m = re.fullmatch(r"add\s+(D\d+)(?:\s+x?(\d+))?", text, re.I)
        if m or text.lower() == "make it two":
            prior = " ".join(str(x.get("content", "")) for x in history if isinstance(x, dict) and x.get("role") == "user")
            if re.search(r"allerg|without|free|no\s+\w+|vegetarian|jain|vegan|under|less|budget|spic|mild|minute|arriv|avoid|only", prior, re.I) or any(not re.fullmatch(r"(search [a-z ]+|add D\d+(?: x?\d+)?|make it two|cart|view cart|preview|order|checkout|yes|no)", str(x.get("content", "")).strip(), re.I) for x in history if isinstance(x, dict) and x.get("role") == "user"):
                reply("I cannot apply chat constraints offline. Set diet and allergens in your profile, start a fresh chat, and search again.")
                return
            if m:
                call("add_to_cart", {"dish_id": m.group(1).upper(), "quantity": int(m.group(2) or 1)})
            else:
                cart = call("view_cart", {})
                if len(cart["items"]) != 1:
                    reply("Which single dish should be two?")
                    return
                call("add_to_cart", {"dish_id": cart["items"][0]["id"], "quantity": 2, "mode": "set"})
            preview(user, emit)
            return
        if text.lower() in ("cart", "view cart"):
            call("view_cart", {})
            reply("Cart shown. Say preview to review before ordering.")
            return
        if text.lower() in ("preview", "order", "checkout"):
            preview(user, emit)
            return
        reply("Offline mode understands search paneer, add D0001, make it two, cart and preview. What dish should I search for?")
    except ValueError as exc:
        reply(str(exc))


