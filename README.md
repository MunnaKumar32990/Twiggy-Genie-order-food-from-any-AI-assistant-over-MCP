# Twiggy Genie

Order from a simulated six-city food catalogue through Genie chat or a bearer-authenticated MCP client. The bundled challenge dataset contains 120 restaurants and 3,000 dishes. Orders are simulated. No payment or dispatch takes place.

**Release status** — Local production build and loopback MCP verified. Public deployment pending. See [deployment](DEPLOY.md) and [architecture](ARCHITECTURE.md).

## Run locally

Use Python 3.13 and Node.js 22. Run these commands in the repository root with an active Python virtual environment.

```sh
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Startup creates missing tables and seeds the catalogue. A clean checkout uses local SQLite. An existing root `.env` can point at a different database. Review [.env.example](.env.example) before running against a shared database. For frontend development run `npm --prefix frontend run dev` with the API running.

**Test login** — Select Instant Sandbox Profile on the sign-up screen. Each click creates a separate evaluation account without a shared password. To test persistent credentials, sign up with a new email and password, log out and log in again.

Try “order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian” with the default Bengaluru profile. The local browser check returned a ₹297 dosa including delivery, with a 21-minute ETA. Try “do not confirm”, then “preview” and “yes”. An order over ₹2,000 requires another affirmative response.

## Connect an MCP assistant

Create an isolated user. Accepted diets are veg, jain, eggetarian and nonveg.

```sh
curl -X POST http://127.0.0.1:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

The response is `{"token":"..."}`. In MCP Inspector choose Streamable HTTP, use `http://127.0.0.1:8000/mcp` and set the header `Authorization: Bearer <token>`. Replace the origin with the deployed HTTPS origin for remote clients. Keep the token private.

| Tool | Main inputs | Result |
|---|---|---|
| search_restaurants | query, city, cuisine, diet, max_price, min_rating, max_eta_minutes, min_spice, max_spice, limit | Open restaurants with matching dishes |
| get_menu | restaurant_id, safe_only and optional filters | Dishes, safety flags and ETA |
| add_to_cart | dish_id, quantity, optional notes, max_total, replace_id, set_quantity | Updated single-restaurant cart |
| view_cart | None | Items, fees, total and ETA |
| preview_order | None | Snapshot, confirmation_id and expiry |
| place_order | confirmation_id, optional confirm_high_value | Order after consent and server validation |
| track_order | order_id | Current simulated status |
| cancel_order | order_id | Cancelled order if eligible |

A search price cap applies to individual dishes. Cart totals include delivery. External clients must show the preview, obtain user consent and ask a second time above ₹2,000 before passing `confirm_high_value=true`. Confirmation IDs expire after 600 seconds by default.

## Verification

```sh
python -m pytest -q
python evals/run_evals.py latest
python backend/tests/test_remote.py http://127.0.0.1:8000
```

The first two commands create isolated temporary SQLite databases. The third requires a running service and creates, tracks and cancels a simulated order through the Python MCP SDK. The suite also runs this client against an ephemeral loopback server.

| Local check | Result |
|---|---:|
| Pytest, including SDK and concurrent redemption | 25/25 |
| Supplied intents | 40/40 |
| Additional adversarial checks | 12/12 |
| Recorded constraint violations | 0 |
| Mean tool calls per supplied intent | 3.4 |
| Mean local latency per supplied intent | 221.2 ms |
| Estimated LLM cost, deterministic planner | US$0 |
| TypeScript and Vite production build | Passed |

[Current report](evals/results/verified.md) · [Case data](evals/results/verified.json) · [Earlier strict run](evals/results/strict_baseline.md)

The grader enumerates available dishes independently of search ranking, using shared diet, distance and fee helpers. It checks that feasible orders have the expected dish, quantity, bill and ETA, then sends “yes” and compares the resulting order. Clarifications and infeasible requests are graded separately. Of 40 supplied cases, 17 completed a simulated purchase, 6 asked for clarification, 11 had no match and 6 declined allergy conflicts. The sample includes repeated prompts in different cities. Timings exclude profile creation, catalogue enumeration and additional traps. These results do not predict the organizer's hidden tests or hosted latency.

Two dataset details matter. “Spice House 7” is not the name of R007 in this catalogue. The grader permits no match for that exact name and separately checks all eight flagged descriptions. The ten-biryani office request has a ₹400 profile limit. A separate funded test actually crosses ₹2,000. Older baseline and post_fix reports used a less demanding grader and are retained for historical comparison.

## Feature status and limits

- Authentication, address, profile, dietary filtering, cart editing, order simulation and eight MCP tools are implemented. Genie calls the registered tool functions in process.
- SSE delivers tool events and order transitions in chat. Text is streamed in chunks after planning. Preferences use previous orders.
- The guest link opens a public group menu. Anyone with the link can see the shared list and add items until the host locks it. Host import applies cart rules.
- Voice input and output require a compatible browser and microphone permission. Hinglish uses common phrases. Explore uses Indian local time and a user-selected weather condition.
- The default planner uses rules. Groq and OpenRouter are optional for read-only recommendations. External model calls, microphone behavior, container startup and public hosting were not verified in the local release run.

## AI usage log

Codex assisted with repository review, consent and budget regression tests, cart and agent changes, MCP SDK integration, UI fixes, stricter evaluation, release packaging and documentation. The local evaluation used no paid model. The [architecture walkthrough](ARCHITECTURE.md) explains the consent boundary and an observed evaluation failure.
