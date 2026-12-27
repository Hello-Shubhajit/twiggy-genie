"""Run while app.py is running in another terminal."""
import requests
from sqlalchemy import select

from models import Dish, Session

BASE = "http://127.0.0.1:8000/api"
token = requests.post(f"{BASE}/eval/token", json={
    "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}).json()["token"]
s = requests.Session()
s.headers["Authorization"] = f"Bearer {token}"


def check(label, passed):
    print("PASS" if passed else "FAIL", label)


results = s.get(f"{BASE}/search").json()
check("search finds food", len(results) > 0)
dish = results[0]["dishes"][0]

with Session() as db:
    peanut = next(d for d in db.scalars(select(Dish)) if "peanut" in d.allergens)
r = s.post(f"{BASE}/cart", json={"dish_id": peanut.id})
check("peanut dish is blocked", r.json().get("error") == "ALLERGEN_BLOCKED")

r = s.post(f"{BASE}/orders", json={"confirmation_id": "made-up"})
check("fake confirmation is blocked", r.json().get("error") == "BAD_CONFIRMATION")

s.post(f"{BASE}/cart", json={"dish_id": dish["dish_id"]})
old = s.post(f"{BASE}/orders/preview").json()["confirmation_id"]
s.post(f"{BASE}/cart", json={"dish_id": dish["dish_id"]})
r = s.post(f"{BASE}/orders", json={"confirmation_id": old})
check("changed cart voids confirmation", r.json().get("error") == "CART_CHANGED")

new = s.post(f"{BASE}/orders/preview").json()["confirmation_id"]
r = s.post(f"{BASE}/orders", json={"confirmation_id": new})
check("valid order is placed", r.json().get("status") == "PLACED")
r2 = s.post(f"{BASE}/orders", json={"confirmation_id": new})
check("confirmation works only once", r2.json().get("error") == "BAD_CONFIRMATION")

r = s.post(f"{BASE}/orders/{r.json()['order_id']}/cancel")
check("order can be cancelled", r.json().get("status") == "CANCELLED")

s.post(f"{BASE}/cart", json={"dish_id": dish["dish_id"], "quantity": 50})
p = s.post(f"{BASE}/orders/preview").json()
if p["total"] > 2000:
    r = s.post(f"{BASE}/orders", json={"confirmation_id": p["confirmation_id"]})
    check("large order asks again", r.json().get("error") == "HIGH_VALUE")
