import json

from sqlalchemy import func, select

from models import Base, Dish, Restaurant, Session, engine


def load(name):
    with open(f"data/{name}.json", encoding="utf-8") as f:
        return json.load(f)


Base.metadata.create_all(engine)

with Session() as db:
    for row in load("restaurants"):
        db.merge(Restaurant(**row))
    db.flush()  
    for row in load("dishes"):
        db.merge(Dish(**row))
    db.commit()
    print("Restaurants:", db.scalar(select(func.count()).select_from(Restaurant)))
    print("Dishes:", db.scalar(select(func.count()).select_from(Dish)))