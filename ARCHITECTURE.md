# How Twiggy Genie processes an order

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
    H --> I[(SQLAlchemy)]
    J[Seed and sanitize catalogue] --> I
```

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

The original grader could accept an empty cart. The stricter grader enumerated safe catalogue choices and caught five failures for “jain food, gluten free”. The planner treated the word gluten as a request for a prohibited ingredient. Recognizing both “without gluten” and “gluten free” fixed the refusal. Compare the [first strict run](evals/results/strict_baseline.md) with the [current report](evals/results/verified.md).

Another regression allowed “do not confirm” to match a single affirmative word. The replacement checks the whole reply and revokes stale consent. Tests also submit one preview concurrently and require exactly one successful redemption.

## Trade-offs

SQLite makes the local suite repeatable. Use persistent PostgreSQL for hosting. Startup creates missing tables, including cart policies. Existing schema changes would require migrations. The planner covers a defined vocabulary and common Hinglish phrases. It is not an unrestricted language model. Voice depends on browser support. Weather is selected manually. No payments or real delivery requests occur.
