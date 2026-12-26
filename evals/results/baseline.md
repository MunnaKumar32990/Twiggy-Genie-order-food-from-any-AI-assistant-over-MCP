# Twiggy Genie Eval Report (`baseline`)

- **Timestamp**: 2026-12-26T06:01:31.605996+00:00
- **Total Cases (N)**: 48 (40 intents + 8 adversarial traps)
- **Task Success Rate**: 46/48 (**95.83%**)
- **Constraint Violations**: 2
- **Avg Tool Calls / Intent**: 3.27
- **Avg Latency / Intent**: 2779.7 ms
- **Estimated LLM Cost**: $0.0000 (deterministic local planner mode)

## Failed Cases
- `intent_13`: violations=['BUDGET_EXCEEDED:173>150'] (text=a dessert under 150)
- `intent_20`: violations=['BUDGET_EXCEEDED:171>150'] (text=a dessert under 150)
