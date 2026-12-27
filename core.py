"""Commerce logic and safety rules. Flask and MCP both call these functions."""
import hashlib
import json
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from models import CartItem, Dish, Order, Preview, PreviewPromo, Rating, Restaurant

HIGH_VALUE = 2000
IST = timezone(timedelta(hours=5, minutes=30))


class Blocked(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_open(r):
    if not r.is_open:
        return False
    start, end = r.open_hours.split("-")
    now = datetime.now(IST).strftime("%H:%M")
    if start <= end:
        return start <= now < end
    return now >= start or now < end  # open past midnight


def travel_minutes(user, r):
    """Straight-line distance at 25 km/h."""
    lat1, lat2 = math.radians(user.lat), math.radians(r.lat)
    a = (math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2)
         * math.sin(math.radians(r.lng - user.lng) / 2) ** 2)
    km = 12742 * math.asin(math.sqrt(a))
    return math.ceil(km / 25 * 60)


def unsafe_reason(user, dish):
    """Returns (code, message) if this user must not get this dish."""
    bad = sorted(set(dish.allergens) & set(user.allergens))
    if bad:
        return "ALLERGEN_BLOCKED", f"{dish.name} contains {', '.join(bad)}"
    allowed = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"},
               "nonveg": {"veg", "egg", "nonveg"}}[user.diet]
    if dish.veg_type not in allowed or (user.diet == "jain" and not dish.jain_friendly):
        return "DIET_BLOCKED", f"{dish.name} does not fit a {user.diet} diet"
    return None


def dish_info(dish, r, user):
    # The restaurant description is left out on purpose (prompt injections)
    return {"dish_id": dish.id, "name": dish.name, "price": dish.price,
            "spice_level": dish.spice_level, "veg_type": dish.veg_type,
            "allergens": dish.allergens, "rating": dish.rating,
            "eta_minutes": dish.prep_minutes + travel_minutes(user, r)}


def search(db, user, query="", cuisine="", max_price=None, min_rating=0,
           max_eta=None, min_spice=1, limit=10, veg_only=False):
    """Open restaurants in the user's city with dishes that are safe for them."""
    rows = db.execute(
        select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == user.city)).all()
    found = {}
    for dish, r in rows:
        if not is_open(r) or unsafe_reason(user, dish) or (veg_only and dish.veg_type != "veg"):
            continue
        info = dish_info(dish, r, user)
        if (query.lower() not in dish.name.lower()
                or cuisine.lower() not in r.cuisine.lower()
                or (max_price is not None and dish.price > max_price)
                or (max_eta is not None and info["eta_minutes"] > max_eta)
                or r.rating < min_rating or dish.spice_level < min_spice):
            continue
        entry = found.setdefault(r.id, {"restaurant_id": r.id, "name": r.name,
                                        "cuisine": r.cuisine, "rating": r.rating,
                                        "dishes": []})
        entry["dishes"].append(info)
    results = sorted(found.values(), key=lambda x: -x["rating"])[:limit]
    for entry in results:
        entry["dishes"] = sorted(entry["dishes"], key=lambda d: -d["rating"])[:3]
    return results


def get_menu(db, user, restaurant_id):
    r = db.get(Restaurant, restaurant_id)
    if not r:
        raise Blocked("NOT_FOUND", "no such restaurant")
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r.id)).all()
    safe = [dish_info(d, r, user) for d in dishes if not unsafe_reason(user, d)]
    return {"restaurant_id": r.id, "name": r.name, "open_now": is_open(r),
            "dishes": safe, "hidden_as_unsafe": len(dishes) - len(safe)}


def cart_rows(db, user):
    return db.execute(
        select(CartItem, Dish).join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.user_id == user.id).order_by(Dish.id)).all()


def view_cart(db, user):
    rows = cart_rows(db, user)
    if not rows:
        return {"items": [], "total": 0}
    r = db.get(Restaurant, rows[0][1].restaurant_id)
    total = sum(item.quantity * d.price for item, d in rows)
    return {"restaurant_id": r.id, "restaurant": r.name,
            "items": [{"dish_id": d.id, "name": d.name, "quantity": item.quantity,
                       "price": d.price} for item, d in rows],
            "total": total,
            "eta_minutes": max(d.prep_minutes for _, d in rows) + travel_minutes(user, r)}


def add_to_cart(db, user, dish_id, quantity=1, clear_cart=False, set_quantity=False):
    """Adds to the quantity. A negative quantity reduces it."""
    if type(quantity) is not int or not -50 <= quantity <= 50 or quantity == 0:
        raise Blocked("BAD_QUANTITY", "quantity must be a whole number from -50 to 50, not 0")
    dish = db.get(Dish, dish_id)
    if not dish:
        raise Blocked("NOT_FOUND", "no such dish")
    reason = unsafe_reason(user, dish)
    if reason and quantity > 0:
        raise Blocked(*reason)
    if quantity > 0 and not is_open(db.get(Restaurant, dish.restaurant_id)):
        raise Blocked("RESTAURANT_CLOSED", "this restaurant is closed")
    if clear_cart:
        db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    rows = cart_rows(db, user)
    if rows and rows[0][1].restaurant_id != dish.restaurant_id:
        raise Blocked("DIFFERENT_RESTAURANT",
                      "cart has another restaurant's food; ask before clear_cart")
    item = db.get(CartItem, (user.id, dish_id))
    new_quantity = (item.quantity if item and not set_quantity else 0) + quantity
    if new_quantity > 50:
        raise Blocked("BAD_QUANTITY", "maximum 50 of one dish")
    if new_quantity <= 0:
        if item:
            db.delete(item)
    elif item:
        item.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=new_quantity))
    db.commit()
    return view_cart(db, user)


def check_cart(db, user):
    """Re-checks the whole cart before preview and before ordering."""
    rows = cart_rows(db, user)
    if not rows:
        raise Blocked("EMPTY_CART", "the cart is empty")
    for _, dish in rows:
        reason = unsafe_reason(user, dish)
        if reason:
            raise Blocked(*reason)
    if not is_open(db.get(Restaurant, rows[0][1].restaurant_id)):
        raise Blocked("RESTAURANT_CLOSED", "this restaurant is closed")
    return view_cart(db, user)


def cart_hash(user, cart):
    data = json.dumps([cart["items"], user.address, user.lat, user.lng], sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


PROMOS = {"WELCOME50": {"flat": 50, "min": 199},
          "TWIGGY10": {"percent": 10, "cap": 100, "min": 299}}


def price_bill(subtotal, code=""):
    discount = 0
    if code:
        promo = PROMOS.get(code)
        if not promo or subtotal < promo["min"]:
            raise Blocked("BAD_PROMO", "unknown code, or order is below its minimum")
        discount = promo.get("flat") or min(promo["cap"], subtotal * promo["percent"] // 100)
    delivery = 0  # no fees, so "under ₹300" means what the user pays
    gst = 0
    return {"subtotal": subtotal, "discount": discount, "delivery_fee": delivery,
            "platform_fee": 0, "gst": gst, "promo_code": code,
            "payable": subtotal - discount + delivery + gst}


def preview_order(db, user, max_total=None, promo_code=""):
    cart = check_cart(db, user)
    code = str(promo_code or "").strip().upper()
    bill = price_bill(cart["total"], code)
    if max_total is not None and bill["payable"] > max_total:
        raise Blocked("OVER_LIMIT", f"total {bill['payable']} is above the limit {max_total}")
    preview = Preview(id=secrets.token_urlsafe(16), user_id=user.id,
                      cart_hash=cart_hash(user, cart), total=bill["payable"],
                      expires_at=utcnow() + timedelta(minutes=5))
    db.add(preview)
    db.flush()
    db.add(PreviewPromo(preview_id=preview.id, code=code))
    db.commit()
    return {**cart, **bill, "confirmation_id": preview.id,
            "over_budget": bill["payable"] > user.budget,
            "needs_high_value_confirmation": bill["payable"] > HIGH_VALUE}


def place_order(db, user, confirmation_id, confirm_high_value=False):
    preview = db.get(Preview, str(confirmation_id), with_for_update=True)
    if not preview or preview.user_id != user.id or preview.used:
        raise Blocked("BAD_CONFIRMATION", "invalid or used confirmation id")
    if preview.expires_at < utcnow():
        raise Blocked("EXPIRED", "confirmation expired; preview again")
    cart = check_cart(db, user)
    if preview.cart_hash != cart_hash(user, cart):
        raise Blocked("CART_CHANGED", "cart changed; preview again")
    promo = db.get(PreviewPromo, preview.id)
    payable = price_bill(cart["total"], promo.code if promo else "")["payable"]
    if payable > HIGH_VALUE and confirm_high_value is not True:
        raise Blocked("HIGH_VALUE", f"total {payable} needs a second confirmation")
    order = Order(user_id=user.id, restaurant_id=cart["restaurant_id"],
                  items=cart["items"], total=payable, created_at=utcnow())
    preview.used = True
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return order_info(order)


def order_status(order):
    """Simulator: the status follows from the time since ordering."""
    if order.cancelled_at:
        return "CANCELLED"
    age = (utcnow() - order.created_at).total_seconds()
    for limit, status in ((30, "PLACED"), (60, "ACCEPTED"), (180, "PREPARING"),
                          (300, "OUT_FOR_DELIVERY")):
        if age < limit:
            return status
    return "DELIVERED"


def order_info(order):
    return {"order_id": order.id, "status": order_status(order),
            "items": order.items, "total": order.total}


def find_order(db, user, order_id):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise Blocked("NOT_FOUND", "no such order")
    return order


def track_order(db, user, order_id):
    return order_info(find_order(db, user, order_id))


def cancel_order(db, user, order_id):
    order = find_order(db, user, order_id)
    if order_status(order) not in ("PLACED", "ACCEPTED"):
        raise Blocked("TOO_LATE", "the order can no longer be cancelled")
    order.cancelled_at = utcnow()
    db.commit()
    return order_info(order)


def addons(db, user):
    """Cheap extras (safe for this user) from the cart's restaurant."""
    cart = view_cart(db, user)
    if not cart["items"]:
        return []
    have = {i["dish_id"] for i in cart["items"]}
    menu = get_menu(db, user, cart["restaurant_id"])["dishes"]
    return sorted((d for d in menu if d["dish_id"] not in have and d["price"] <= 150),
                  key=lambda d: -d["rating"])[:4]


def history(db, user):
    orders = db.scalars(select(Order).where(Order.user_id == user.id)
                        .order_by(Order.id.desc())).all()
    counts, past = {}, []
    for o in orders:
        if not o.cancelled_at:
            for i in o.items:
                counts[i["name"]] = counts.get(i["name"], 0) + 1
    for o in orders[:8]:
        rating = db.get(Rating, o.id)
        past.append({**order_info(o), "stars": rating.stars if rating else None})
    usual = [{"name": n, "times": t} for n, t in sorted(counts.items(), key=lambda x: -x[1])[:3]]
    return {"orders": past, "usual": usual}


def reorder(db, user, order_id):
    items = find_order(db, user, order_id).items
    for n, item in enumerate(items):
        add_to_cart(db, user, item["dish_id"], item["quantity"], clear_cart=n == 0)
    return view_cart(db, user)


def rate_order(db, user, order_id, stars):
    order = find_order(db, user, order_id)
    if order_status(order) != "DELIVERED":
        raise Blocked("NOT_DELIVERED", "you can rate after delivery")
    if type(stars) is not int or not 1 <= stars <= 5:
        raise Blocked("BAD_RATING", "stars must be 1 to 5")
    db.merge(Rating(order_id=order.id, stars=stars))
    db.commit()
    return {"order_id": order.id, "stars": stars}