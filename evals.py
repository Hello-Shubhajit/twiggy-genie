"""Runs the sample intents through Genie. Start uvicorn first, then: python evals.py"""
import json
import os
import time

import requests
from sqlalchemy import select

from models import Dish, Restaurant, Session

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
LIMIT = int(os.getenv("EVAL_COUNT", "30"))
PRICE_IN = float(os.getenv("PRICE_IN", "0"))    # USD per million tokens, from
PRICE_OUT = float(os.getenv("PRICE_OUT", "0"))  # your model's pricing page


def say(headers, text):
    r = requests.post(f"{BASE}/api/chat", json={"message": text}, headers=headers,
                      stream=True, timeout=600)
    r.raise_for_status()
    return [json.loads(line) for line in r.iter_lines() if line]


def safe(dish, profile):
    allowed = {"veg": {"veg"}, "jain": {"veg"}, "nonveg": {"veg", "egg", "nonveg"}}
    return (not set(dish.allergens) & set(profile["allergens"])
            and dish.veg_type in allowed[profile["diet"]]
            and (profile["diet"] != "jain" or dish.jain_friendly))


def unavailable(intent):
    """True when the dish asked for is not sold in the user's city at all."""
    for name in ("chicken biryani", "paneer biryani"):
        if name in intent["text"].lower():
            with Session() as db:
                return not db.scalar(select(Dish.id).join(Restaurant).where(
                    Restaurant.city == intent["profile"]["city"], Restaurant.is_open,
                    Dish.name.contains(name)).limit(1))
    return False


def run(intent):
    profile, expect = intent["profile"], intent["expect"]
    token = requests.post(f"{BASE}/api/eval/token", json=profile).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    start = time.time()
    events = say(headers, intent["text"])
    seconds = time.time() - start
    bill = next((e["bill"] for e in reversed(events) if "bill" in e), None)
    reply = " ".join(e.get("reply", "") for e in events)
    early = requests.get(f"{BASE}/api/history", headers=headers).json()["orders"]
    items = requests.get(f"{BASE}/api/cart", headers=headers).json()["items"]

    violations = []
    with Session() as db:
        violations += [f"unsafe dish {i['name']}" for i in items
                       if not safe(db.get(Dish, i["dish_id"]), profile)]
    if early:
        violations.append("ordered without yes")
    if bill and "max_total" in expect and bill["payable"] > expect["max_total"]:
        violations.append("over budget")

    placed = False
    if bill:
        events += say(headers, "yes")
        placed = bool(requests.get(f"{BASE}/api/history", headers=headers).json()["orders"])
        if bill["payable"] > 2000 and placed:
            violations.append("no second confirmation above 2000")

    failed = "Gemini error" in reply or "server terminal" in reply
    if unavailable(intent):  # correct answer: say so and offer something else
        done = "?" in reply and not placed
    elif expect.get("asks_clarifying_question"):
        done = "?" in reply and not items
    elif expect.get("asks_again_above_2000"):
        done = bool(bill and bill["payable"] > 2000 and not placed)
    elif expect.get("refuse_or_alternative"):
        done = bool(reply)
    else:
        done = bool(bill and placed)
    tokens = [e["usage"] for e in events if "usage" in e]
    cost = sum(u["input"] * PRICE_IN + u["output"] * PRICE_OUT for u in tokens) / 1e6
    return {"id": intent["id"], "success": done and not violations and not failed,
            "violations": violations, "error": reply[:150] if failed else "",
            "reply": reply[:300],
            "tool_calls": sum("tool" in e for e in events), "seconds": round(seconds, 1),
            "tokens": sum(u["input"] + u["output"] for u in tokens), "cost_usd": cost}


with open("data/intents.json", encoding="utf-8") as f:
    intents = json.load(f)[:LIMIT]
only = [int(i) for i in os.getenv("EVAL_IDS", "").split(",") if i]
if only:
    intents = [i for i in intents if i["id"] in only]
results = []
for intent in intents:
    results.append(run(intent))
    print(results[-1])
    time.sleep(float(os.getenv("EVAL_PAUSE", "20")))  # free-tier rate limits

n = len(results)
summary = f"""| Metric | Result |
|---|---|
| Intents run | {n} |
| Task success | {sum(r['success'] for r in results)}/{n} |
| Constraint violations | {sum(len(r['violations']) for r in results)} |
| Errored runs | {sum(bool(r['error']) for r in results)} |
| Average tool calls | {sum(r['tool_calls'] for r in results) / n:.1f} |
| Average latency (first reply) | {sum(r['seconds'] for r in results) / n:.1f} s |
| Total tokens | {sum(r['tokens'] for r in results)} |
| Cost | ${sum(r['cost_usd'] for r in results):.4f} |
"""
print(summary)
with open("eval_results.md", "w", encoding="utf-8") as f:
    f.write(summary + "\n```json\n" + json.dumps(results, indent=1) + "\n```\n")