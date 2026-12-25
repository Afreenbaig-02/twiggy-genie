# Twiggy Genie (work in progress)
This is an unfinished prototype, not a submission-ready or production service. It contains a SQLite commerce core and an experimental stateless JSON-RPC HTTP adapter. A preliminary Genie chat is included; sample-intent evals and deployment are not yet implemented.
## Run locally
Requires Python 3.13; no third-party packages for this prototype. From this directory run `python server.py`. It binds to 127.0.0.1:8000 by default. The dataset is loaded from `data/twiggy_genie_v1` and SQLite is created locally.
## Test token
POST `/api/eval/token` with JSON, for example `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`. The response is `{"token":"..."}` for a fresh user. Send it in `Authorization: Bearer <token>` to POST `/mcp`. Only use synthetic profiles locally.
The adapter lists search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. It accepts JSON-RPC initialize, tools/list and tools/call over HTTP. A limited official MCP Python SDK 2.4.1 smoke test initialized, listed all eight tools and called search. Broader compatibility remains unverified.
## Safety and status
The commerce layer checks diet, allergens and restaurant availability in cart/order paths. A preview stores an expiring, user-bound cart digest; placement checks and consumes it transactionally. Budget and high-value flags are checked during placement. Restaurant descriptions are not returned by search or menu. These controls need broader adversarial and concurrency testing.
Smoke tests so far: Python compilation; a synthetic profile token, tools/list, and a filtered search over HTTP; one direct commerce add/preview/place/track/cancel path. These are not the required 25-intent agent evals and no success, latency or cost figures are claimed. The app is not hardened for public deployment.

## Unit tests
Run `python -m unittest -v test_commerce`. Four local invariant tests passed on Python 3.13 (confirmation binding, expiry and changed carts; isolation; diet/allergen and closed-restaurant guards; high-value reconfirmation). These are not the sample-intent agent evals.


## Experimental Genie
Run python genie.py instead of server.py and open http://127.0.0.1:8000/. Set OPENAI_API_KEY in the server environment to enable model calls; optional OPENAI_BASE_URL and OPENAI_MODEL select the provider and model. Do not commit keys or use real profiles in this prototype.
Genie streams replies and tool traces with a live cart. A synthetic signup and cart fetch were checked locally. Model-backed conversations, multi-turn edits and guardrails have not yet been evaluated.
For the limited MCP client smoke test, install the official Python MCP SDK 2.4.1 in a virtual environment and run python check_mcp_client.py with the local server on port 8000. This is not the required sample-intent evaluation.

## Evaluation scaffold (not a reported benchmark)
Run `python -m unittest -v`: 10 local commerce, Genie control-flow and offline-mode tests passed on Python 3.13. Genie tests stub the model and do not measure model quality.
Run `python eval_genie.py --limit 25` to attempt the first 25 supplied intents in-process with an isolated temporary database. Set OPENAI_API_KEY and optionally OPENAI_BASE_URL and OPENAI_MODEL in the environment. Provider requests may incur charges; do not commit credentials or private traces.
No live model eval was run here: the key was unavailable. The scaffold checks some safety and confirmation properties, counts tool events and latency, and saves traces. It does not exercise HTTP/MCP transport, judge all expectations, capture provider usage, or calculate reliable task success. Success and cost are null pending manual review and usage instrumentation. This does not satisfy M6.

## MCP integration check
With the official Python MCP SDK 2.4.1 and httpx2 in .venv, run `.venv/Scripts/python.exe check_mcp_flow.py` on Windows. It starts a loopback server on an ephemeral port with a temporary SQLite database.
One synthetic two-user flow passed locally on 2026-12-25: auth, safe search and menu, diet and peanut rejection, confirmation binding to user and changed cart, placement, isolation, tracking and cancellation. This is not comprehensive security or remote-client validation and is not the 25-intent agent evaluation.


## Limited no-key mode
Without a key, Genie supports explicit commands: search paneer, add D0001, make it two, cart and preview. Use IDs returned by search.
The preview requires yes. Profile diet and allergens are enforced by commerce. This restricted fallback is not natural-language ordering; arbitrary chat constraints are not reliably interpreted.
Set profile constraints before a fresh chat. Typed MCP output schemas and a synthetic SDK flow were tested; live model evaluation, production deployment and the required 25-intent benchmark remain incomplete.
