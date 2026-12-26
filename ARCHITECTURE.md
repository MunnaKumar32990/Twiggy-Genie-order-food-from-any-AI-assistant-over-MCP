# How Twiggy Genie processes an order

## Public deployment

[Genie web app](https://twiggy-genie-21g7.onrender.com/) · [Health check](https://twiggy-genie-21g7.onrender.com/health) · [REST contract](https://twiggy-genie-21g7.onrender.com/docs) · [Streamable HTTP MCP](https://twiggy-genie-21g7.onrender.com/mcp)

Render built [release ee08dfb](https://github.com/MunnaKumar32990/Twiggy-Genie-order-food-from-any-AI-assistant-over-MCP/commit/ee08dfb5400c39932d0588467f4873484d0184d9) from the [Dockerfile](Dockerfile). FastAPI serves the compiled frontend, REST routes and MCP on one HTTPS origin. Render supplies the Neon connection string at runtime. The live catalogue contains 120 restaurants and 3,000 dishes.

```mermaid
flowchart LR
    A[External MCP assistant] -->|Streamable HTTP, Bearer| B[/mcp]
    B --> C[Typed MCP tool functions]
    D[React chat] -->|POST /api/chat/stream| E[Genie planner]
    E -->|Authenticated in-process calls| C
    D -->|Cart edits and order SSE| F[FastAPI routers]
    C --> G[Catalogue, cart and order services]
    F --> G
    G --> H[Diet, allergens, restaurant and budget checks]
    H -->|SQLAlchemy| I[(Neon PostgreSQL)]
    J[Seed and sanitize catalogue] --> I
```

## Verification boundaries

The [Render evaluation](evals/results/live.md) completed on 26 December 2026 at 09:53 UTC against release `ee08dfb`. All 40 supplied intents and 12 adversarial checks passed with zero recorded constraint violations. The [case log](evals/results/live.json) includes each action, latency, tool count and trap outcome. Of the 40 intents, 17 reached a confirmed simulated purchase, 6 required clarification, 11 found no match and 6 triggered allergy refusals.

The sequential run averaged 3.4 tool calls and 9,966.1 ms per intent. Median latency was 5.16 seconds and the nearest-rank 95th percentile was 19.69 seconds. Timing starts after profile creation and reference enumeration, includes any confirmation round trip and excludes the 12 traps. The deterministic planner incurred an estimated US$0 in model charges.

- **Browser.** A vegetarian Bengaluru profile excluding peanuts received a ₹297 dosa preview with a 21-minute ETA. “Do not confirm” kept the cart and revoked the preview. A read-only Neon query verified the stored state.
- **HTTP evaluation.** The [grader](evals/run_evals.py) sends profile creation, chat, cart, menu and order requests to Render in live mode. It checks unauthenticated access at `/mcp`. A temporary SQLite copy of the bundled catalogue supplies expected outcomes and test inputs. The injection check fetches all eight flagged menus over HTTPS and compares the returned descriptions with the sanitized reference.
- **MCP transport.** The [Python SDK client](backend/tests/test_remote.py) separately initialized a session, checked input and output schemas and invoked all eight tools on Render. Neon recorded the ₹173 test order as cancelled. This check is separate from the 52 evaluation cases.

## Trust boundaries

The bearer middleware resolves a stored token digest to a user and resets its context variable after each request. Web routes authenticate separately. Genie calls the registered Python tools directly with the authenticated user ID, avoiding a loopback network hop. The [SDK integration test](backend/tests/test_remote.py) exercises the actual transport and structured responses. Chat evaluations alone cannot prove wire compatibility. Clearing and removing items use the cart service because the eight-tool contract has no removal tool.

The default agent is a rules-based planner. Optional Groq or OpenRouter support is limited to read-only browsing. A model cannot invoke placement, add items or write confirmation state. Enabling a provider sends browsing messages, recent context and tool results to that provider. The deterministic path sends none of these. Catalogue text is sanitized during import and again on read. Ordering decisions use structured fields. A pattern filter alone cannot recognize every possible injection.

## Data model

```mermaid
erDiagram
  USERS ||--o{ AUTH_TOKENS : owns
  USERS ||--o| CART_POLICIES : limits
  USERS ||--o{ CART_ITEMS : holds
  RESTAURANTS ||--o{ DISHES : serves
  DISHES ||--o{ CART_ITEMS : selects
  USERS ||--o{ CONFIRMATION_TOKENS : reviews
  USERS ||--o{ ORDERS : places
  ORDERS ||--|{ ORDER_ITEMS : snapshots
  USERS ||--o{ GROUP_ORDERS : hosts
  GROUP_ORDERS ||--o{ GROUP_ORDER_ITEMS : collects
```

Passwords use salted PBKDF2. Only digests of random bearer tokens are persisted. Cart rows belong to one user and one restaurant. A cart policy stores the explicit spending limit, if given, and the active chat preview ID. Confirmation records capture cart lines, charges, address, expiry, owner and consumption state. Order items retain names, quantities and unit prices. Group links grant guest access to a shared list, including participant names. Only the host can import it. Import replaces the host cart and reports skipped lines. It currently commits individual additions, so it is not an atomic bulk operation.

## Ask, edit or order

1. A vague request or an edit with multiple possible targets triggers one question. A request without a feasible option returns a refusal or asks for changed constraints. The search never silently switches restaurants to replace the current cart.
2. The planner matches dish terms, diet, spice, price and ETA. The profile budget is the default. An explicit chat budget replaces the limit for that cart. A remote MCP client may tighten the limit. Increasing it remotely requires a profile update. The cart service checks the entire subtotal plus one distance-based fee before committing changes. Travel uses city coordinates and the slowest preparation time in the cart.
3. An absolute edit sets the target quantity. A relative edit adds units. A milder replacement preserves the other lines and the original quantity. Cart edits, profile updates and new previews invalidate previous IDs.
4. Only a standalone affirmative response to an active chat preview can place the order through Genie. A refusal revokes the pending ID. Above ₹2,000 the first affirmative triggers another question. External clients must obtain consent themselves and explicitly pass `confirm_high_value=true` for high-value orders.
5. Placement validates owner, expiry, current snapshot, address, budget, opening status, allergens and diet. A conditional database update claims the unused ID before writing the order and clearing the cart in the same transaction. PostgreSQL also locks the user's row during cart and order changes. An order cannot be created by replaying the same consumed ID.
6. The simulator derives PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED from elapsed seconds 0, 10, 25, 45 and 70. Cancellation is allowed through ACCEPTED. SSE sends changes to the order panel and chat. Tool events stream as calls finish. Final text is chunked after planning.

## Walkthrough example

The original grader could accept an empty cart. The stricter grader enumerated safe catalogue choices and caught five failures for “jain food, gluten free”. The planner treated the word gluten as a request for a prohibited ingredient. Recognizing both “without gluten” and “gluten free” fixed the refusal. Compare the [first strict run](evals/results/strict_baseline.md) with the [local regression report](evals/results/verified.md).

Another regression allowed “do not confirm” to match a single affirmative word. The replacement checks the whole reply and revokes stale consent. Tests also submit one preview concurrently and require exactly one successful redemption.

## Trade-offs

SQLite makes the local suite repeatable. Use persistent PostgreSQL for hosting. Startup creates missing tables, including cart policies. Existing schema changes would require migrations. The planner covers a defined vocabulary and common Hinglish phrases. It is not an unrestricted language model. Voice depends on browser support. Weather is selected manually. No payments or real delivery requests occur.
