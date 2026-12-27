"""HTTP routes for the commerce functions in core.py."""
import json
import time

from flask import Blueprint, Response, jsonify, request

import core
from auth import user_from_token
from models import Session

api = Blueprint("api", __name__, url_prefix="/api")


def run(function, *args, **kwargs):
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    with Session() as db:
        user = user_from_token(db, token)
        if not user:
            return jsonify(error="not logged in"), 401
        try:
            return jsonify(function(db, user, *args, **kwargs))
        except core.Blocked as e:
            return jsonify(error=e.code, message=e.message), 422


def body():
    return request.get_json(silent=True) or {}


@api.get("/search")
def search():
    a = request.args
    return run(core.search, query=a.get("query", ""), cuisine=a.get("cuisine", ""),
               max_price=a.get("max_price", type=int),
               min_rating=a.get("min_rating", 0, type=float),
               max_eta=a.get("max_eta", type=int),
               min_spice=a.get("min_spice", 1, type=int),
               veg_only=a.get("veg_only") == "true")


@api.get("/restaurants/<restaurant_id>/menu")
def menu(restaurant_id):
    return run(core.get_menu, restaurant_id)


@api.get("/cart")
def cart():
    return run(core.view_cart)


@api.post("/cart")
def add():
    d = body()
    return run(core.add_to_cart, str(d.get("dish_id")), d.get("quantity", 1),
               d.get("clear_cart") is True, d.get("set_quantity") is True)


@api.post("/orders/preview")
def preview():
    limit = body().get("max_total")
    return run(core.preview_order, limit if type(limit) is int else None,
               body().get("promo_code", ""))


@api.post("/orders")
def place():
    d = body()
    return run(core.place_order, d.get("confirmation_id"), d.get("confirm_high_value"))


@api.get("/orders/<int:order_id>")
def track(order_id):
    return run(core.track_order, order_id)


@api.post("/orders/<int:order_id>/cancel")
def cancel(order_id):
    return run(core.cancel_order, order_id)


@api.get("/addons")
def addons():
    return run(core.addons)


@api.get("/history")
def history():
    return run(core.history)


@api.post("/orders/<int:order_id>/reorder")
def reorder(order_id):
    return run(core.reorder, order_id)


@api.post("/orders/<int:order_id>/rate")
def rate(order_id):
    return run(core.rate_order, order_id, body().get("stars"))


@api.get("/orders/<int:order_id>/stream")
def stream(order_id):
    """Pushes each status change (one JSON line each) until the order ends."""
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")

    def events():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            with Session() as db:
                user = user_from_token(db, token)
                if not user:
                    return
                try:
                    status = core.track_order(db, user, order_id)["status"]
                except core.Blocked:
                    return
            if status != last:
                last = status
                yield json.dumps({"status": status}) + "\n"
            time.sleep(3)

    return Response(events(), mimetype="application/x-ndjson")