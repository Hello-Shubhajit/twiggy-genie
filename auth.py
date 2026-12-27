"""Users and tokens. Shared by the Flask API and, later, the MCP server."""
import hashlib
import secrets

from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

from models import Restaurant, User

DIETS = {"veg", "jain", "eggetarian", "nonveg"}
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(user):
    """Gives the user a new token. Only its hash is saved."""
    token = secrets.token_urlsafe(32)
    user.token_hash = hash_token(token)
    return token


def user_from_token(db, token):
    if not token:
        return None
    return db.scalar(select(User).where(User.token_hash == hash_token(token)))


def clean_profile(db, data):
    """Checks profile fields. Raises ValueError with a readable message."""
    diet = data.get("diet")
    if diet not in DIETS:
        raise ValueError(f"diet must be one of {sorted(DIETS)}")

    allergens = data.get("allergens", [])
    if not isinstance(allergens, list) or any(a not in ALLERGENS for a in allergens):
        # Never silently drop an allergy we don't recognise
        raise ValueError(f"allergens must be a list from {sorted(ALLERGENS)}")

    budget = data.get("budget", 500)
    if not isinstance(budget, int) or budget <= 0:
        raise ValueError("budget must be a positive whole number")

    # Default location: the middle of the city's restaurants
    city = data.get("city")
    lat, lng = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
        .where(Restaurant.city == city)
    ).one()
    if lat is None:
        raise ValueError("unknown city")

    if isinstance(data.get("lat"), (int, float)) and isinstance(data.get("lng"), (int, float)):
        lat, lng = data["lat"], data["lng"]  # the user's real location
    return {"diet": diet, "allergens": allergens, "budget": budget, "city": city,
            "lat": float(lat), "lng": float(lng),
            "address": str(data.get("address", ""))[:255]}


def create_user(db, email, password, data):
    user = User(email=email, password_hash=generate_password_hash(password),
                **clean_profile(db, data))
    db.add(user)
    return user