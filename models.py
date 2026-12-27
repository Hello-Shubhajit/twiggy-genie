"""Database tables for Twiggy Genie."""
import os
from datetime import datetime

from dotenv import load_dotenv
from sqlalchemy import JSON, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()
url = os.environ["DATABASE_URL"]
if url.startswith("mysql://"):  # hosts often give this form
    url = url.replace("mysql://", "mysql+pymysql://", 1)
engine = create_engine(url, pool_pre_ping=True, pool_recycle=280)
Session = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(40), index=True)
    cuisine: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)  # untrusted: never send to the AI
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str] = mapped_column(String(20))
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    veg_type: Mapped[str] = mapped_column(String(10))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list] = mapped_column(JSON)
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(190), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    address: Mapped[str] = mapped_column(String(255), default="")
    city: Mapped[str] = mapped_column(String(40))
    lat: Mapped[float]
    lng: Mapped[float]
    diet: Mapped[str] = mapped_column(String(12))  # veg, jain, eggetarian, nonveg
    allergens: Mapped[list] = mapped_column(JSON)
    budget: Mapped[int] = mapped_column(default=500)


class CartItem(Base):
    __tablename__ = "cart_items"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]


class Preview(Base):
    __tablename__ = "previews"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # confirmation id
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cart_hash: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    expires_at: Mapped[datetime]
    used: Mapped[bool] = mapped_column(default=False)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    items: Mapped[list] = mapped_column(JSON)
    total: Mapped[int]
    created_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]


class PreviewPromo(Base):
    __tablename__ = "preview_promos"
    preview_id: Mapped[str] = mapped_column(ForeignKey("previews.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(20))


class Rating(Base):
    __tablename__ = "ratings"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    stars: Mapped[int]


Base.metadata.create_all(engine)  # creates only the tables that are missing