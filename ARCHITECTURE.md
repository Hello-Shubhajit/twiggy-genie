# Architecture

```mermaid
flowchart LR
  B[Browser] --> F[Flask API]
  B --> G[Genie agent]
  G <--> L[Gemini]
  G -->|MCP| M[/mcp/]
  C[Claude, Inspector] -->|MCP| M
  F --> K[core.py: logic and safety]
  M --> K
  K --> D[(MySQL)]
```

One ASGI app (`main.py`) serves `/mcp` and passes everything else to Flask.

## Data model
```mermaid
erDiagram
  restaurants ||--o{ dishes : has
  users ||--o{ cart_items : holds
  dishes ||--o{ cart_items : in
  users ||--o{ previews : requests
  previews ||--o| preview_promos : uses
  users ||--o{ orders : places
  restaurants ||--o{ orders : receives
  orders ||--o| ratings : gets
```

## Safety
- Diet and allergens are checked on add, preview and order.
- Confirmation ids expire in 5 minutes, work once and are tied to the cart and address.
- The model never gets `place_order`; code calls it after the user says yes.
- Restaurant descriptions are never sent to the model.
- Passwords and tokens are stored as hashes.

## Trade-offs
| Choice | Gain | Cost |
|---|---|---|
| One shared `core.py` | Same rules everywhere | API and MCP deploy together |
| Status computed from time | No background worker | Not a real kitchen |
| Chat history in memory | Simple | Lost on restart; one instance only |
| Plain HTML and JavaScript | No build step | Manual page updates |
| Straight-line ETA | No map service | Approximate times |
| One token per user | Simple revocation | Second login signs out the first |
