"""Run while app.py is running in another terminal."""
import requests

BASE = "http://127.0.0.1:8000"

r = requests.post(f"{BASE}/api/eval/token", json={
    "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
print(r.status_code, r.json())

headers = {"Authorization": f"Bearer {r.json()['token']}"}
r = requests.get(f"{BASE}/api/me", headers=headers)
print(r.status_code, r.json())

r = requests.get(f"{BASE}/api/me")
print(r.status_code, r.json())
