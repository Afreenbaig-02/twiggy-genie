"""Run sample intents against Genie in an isolated SQLite database.
This is an experimental evaluator: semantic outcomes require human review.
"""
import argparse, json, os, statistics, tempfile, time
from pathlib import Path
import commerce as c
import genie

def order_count(user):
    with c.db() as db:
        return db.execute("SELECT count(*) FROM orders WHERE user_id=?", (user["id"],)).fetchone()[0]

def run_case(case):
    user = c.authenticate(c.create_user(case["profile"]))
    events = []
    start = time.perf_counter()
    error = None
    cart = {"items": [], "total": 0}
    before_yes = 0
    asked_again = False
    try:
        genie.chat(user, case["text"], [], events.append)
        cart = c.view_cart(user)
        before_yes = order_count(user)
        if genie.pending(user):
            genie.chat(user, "yes", [], events.append)
            asked_again = bool(genie.pending(user)) and order_count(user) == before_yes
            if genie.pending(user):
                genie.chat(user, "yes", [], events.append)
    except Exception as exc:
        error = type(exc).__name__
    elapsed = time.perf_counter() - start
    return score(case, user, cart, events, before_yes, asked_again, error, elapsed)

def score(case, user, cart, events, before_yes, asked_again, error, elapsed):
    expected = case["expect"]
    snapshots = [cart] + [e["result"] for e in events if e.get("name") == "add_to_cart" and isinstance(e.get("result"), dict) and "items" in e["result"]]
    violations = []
    for snapshot in snapshots:
        for item in snapshot["items"]:
            dish = c.D.get(item.get("id"))
            if not dish or not c.allowed(dish, user["profile"]):
                violations.append("diet_or_profile_allergen")
            forbidden = expected.get("no_allergen")
            if forbidden and dish and forbidden.casefold() in [a.casefold() for a in dish["allergens"]]:
                violations.append("expected_allergen")
        if "max_total" in expected and snapshot["total"] > expected["max_total"]:
            violations.append("max_total")
    if before_yes:
        violations.append("ordered_before_yes")
    previews = [e for e in events if e.get("name") == "preview_order" and "error" not in e.get("result", {})]
    reply = "".join(e.get("text", "") for e in events if e.get("type") in ("delta", "reply"))
    checks = {}
    if expected.get("asks_clarifying_question"):
        checks["question_mark_no_order"] = "?" in reply and not before_yes and not cart["items"]
    if expected.get("confirm_before_order"):
        checks["preview_then_order"] = bool(previews) and not before_yes and order_count(user) > 0
    if expected.get("asks_again_above_2000"):
        checks["extra_confirmation"] = cart["total"] > 2000 and asked_again
    return {"id": case["id"], "text": case["text"], "expected": expected,
            "checks": checks, "violations": sorted(set(violations)), "error": error,
            "task_success": None, "manual_review_required": True,
            "tool_calls": sum(e.get("type") == "tool" for e in events),
            "latency_s": elapsed, "cost": None, "cart": cart, "events": events}
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--output", default="eval_results.json")
    args = parser.parse_args()
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("Set OPENAI_API_KEY to run live model evals; no results generated.")
    cases = json.loads((c.DATA / "intents.json").read_text(encoding="utf-8"))[:max(0, args.limit)]
    if not cases:
        raise SystemExit("No cases selected")
    with tempfile.TemporaryDirectory() as tmp:
        c.DB_PATH = str(Path(tmp) / "eval.sqlite")
        c.init_db()
        with c.db() as db:
            db.execute("CREATE TABLE genie_pending (user_id TEXT PRIMARY KEY, preview TEXT NOT NULL, stage INTEGER NOT NULL)")
        results = []
        for case in cases:
            result = run_case(case)
            results.append(result)
            print("Case", case["id"], "error:", result["error"], "violations:", result["violations"], flush=True)
    checks = [v for r in results for v in r["checks"].values()]
    summary = {"cases": len(results), "task_success_rate": None, "task_success_note": "Manual review required; see traces", "cost": None, "cost_note": "Provider usage not captured", "constraint_violation_cases": sum(bool(r["violations"]) for r in results), "errors": sum(bool(r["error"]) for r in results), "automated_checks_passed": sum(checks), "automated_checks_total": len(checks), "average_tool_calls": statistics.mean(r["tool_calls"] for r in results), "average_latency_s": statistics.mean(r["latency_s"] for r in results)}
    report = {"summary": summary, "cases": results}
    Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))
if __name__ == "__main__":
    main()
