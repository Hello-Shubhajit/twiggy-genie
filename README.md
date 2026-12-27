# Twiggy Genie
Food ordering for AI assistants: Flask commerce API, MCP server and the Genie chat agent.

**Live:** https://twiggy-genie-production-6d163fec.up.railway.app  |  **MCP:** https://twiggy-genie-production-6d163fec.up.railway.app/mcp

## Test logins
| Email | Password | Profile |
|---|---|---|
| veg@demo.test | Demo@12345 | veg, peanut allergy, Bengaluru |
| nonveg@demo.test | Demo@12345 | non-veg, Chennai |

A new login to the same account signs out the earlier one. You can also sign up.

## Test token for MCP
    curl -X POST https://twiggy-genie-production-6d163fec.up.railway.app/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

Connect with Streamable HTTP and the header `Authorization: Bearer <token>`.

## Setup
Python 3.12 and MySQL 8. Copy `env.example` to `.env` and fill it in.

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python seed.py
    python demo_users.py
    uvicorn main:app --port 8000

Tests (with the server running): `python test_accounts.py`, `test_orders.py`, `test_mcp.py`, `evals.py`.

## Feature status
| Feature | Status |
|---|---|
| M1 auth and profile | Done |
| M2 commerce API and order simulator | Done |
| M3 MCP server | Done |
| M4 Genie agent | Done; multi-turn edits lightly tested |
| M5 guardrails | Done; limits below |
| M6 evals | Done |
| G1 streaming and tool trace | Done |
| G2 preference memory | Order history and usual dishes |
| G3 live tracking | Streamed on the confirmation page |
| Bonus features | Not built |

## Evaluation
gemini-flash-lite-latest (free tier), 30 intents, one run.

| Metric | Result |
|---|---|
| Task success | 28/30 |
| Constraint violations | 0 |
| Errored runs | 0 |
| Average tool calls | 3.7 |
| Average latency (first reply) | 11.1 s |
| Total tokens | 291,275 |
| Cost | $0 (free tier) |

If the requested biryani is not sold in the user's city, offering an alternative without
ordering counts as success. Failures: intent 6 (restaurant does not exist), 20 (reply cut off).

## Limits
- Restaurants follow their hours in IST; between 02:00 and 10:00 none are open.
- Payment is a demo, with no delivery fee or tax. Order status is simulated over 5 minutes.
- An outside MCP client can set `confirm_high_value` itself.
- Allergies typed in chat are enforced by Genie only; MCP enforces the saved profile.
- The free AI tier has rate limits, so Genie can be slow or return a quota error.

## AI usage log
| Tool | Used for |
|---|---|
| Me | Setup, code running and testing, feature decisions |
| Claude, Chatgpt | Architecture help , most of the documents, debugging from error logs |
| Gemini (at runtime) | The model behind Genie |

