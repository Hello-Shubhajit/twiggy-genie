"""Creates the public test logins. Safe to run more than once."""
from sqlalchemy import select

from auth import create_user
from models import Session, User

DEMO = [("veg@demo.test", {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}),
        ("nonveg@demo.test", {"diet": "nonveg", "allergens": [], "city": "Chennai"})]

with Session() as db:
    for email, profile in DEMO:
        if not db.scalar(select(User).where(User.email == email)):
            create_user(db, email, "Demo@12345", profile)
    db.commit()
print("Demo users ready")