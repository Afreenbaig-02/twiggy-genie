# Twiggy Genie (work in progress)
This is an unfinished prototype, not a submission-ready or production service. It contains a SQLite commerce core and an experimental stateless JSON-RPC HTTP adapter. Genie chat, end-to-end sample-intent evals, deployment, and real MCP client verification are not yet implemented.
## Run locally
Requires Python 3.13; no third-party packages for this prototype. From this directory run `python server.py`. It binds to 127.0.0.1:8000 by default. The dataset is loaded from `data/twiggy_genie_v1` and SQLite is created locally.
## Test token
POST `/api/eval/token` with JSON, for example `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`. The response is `{"token":"..."}` for a fresh user. Send it in `Authorization: Bearer <token>` to POST `/mcp`. Only use synthetic profiles locally.
The adapter lists search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. It accepts JSON-RPC initialize, tools/list and tools/call over HTTP. This custom adapter has not yet been tested with an official MCP client; compatibility is not claimed.
## Safety and status
The commerce layer checks diet, allergens and restaurant availability in cart/order paths. A preview stores an expiring, user-bound cart digest; placement checks and consumes it transactionally. Budget and high-value flags are checked during placement. Restaurant descriptions are not returned by search or menu. These controls need broader adversarial and concurrency testing.
Smoke tests so far: Python compilation; a synthetic profile token, tools/list, and a filtered search over HTTP; one direct commerce add/preview/place/track/cancel path. These are not the required 25-intent agent evals and no success, latency or cost figures are claimed. The app is not hardened for public deployment.

## Unit tests
Run `python -m unittest -v test_commerce`. Four local invariant tests passed on Python 3.13 (confirmation binding, expiry and changed carts; isolation; diet/allergen and closed-restaurant guards; high-value reconfirmation). These are not the sample-intent agent evals.
