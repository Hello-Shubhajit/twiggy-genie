"""The eight MCP tools. Each one is a thin wrapper over core.py."""
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

import core
from auth import user_from_token
from models import Session


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: int
    spice_level: int
    veg_type: str
    allergens: list[str]
    rating: float
    eta_minutes: int


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    dishes: list[DishOut]


class SearchOut(BaseModel):
    restaurants: list[RestaurantOut]


class MenuOut(BaseModel):
    restaurant_id: str
    name: str
    open_now: bool
    dishes: list[DishOut]
    hidden_as_unsafe: int


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int


class CartOut(BaseModel):
    items: list[CartItemOut]
    total: int
    restaurant_id: str | None = None
    restaurant: str | None = None
    eta_minutes: int | None = None


class PreviewOut(CartOut):
    confirmation_id: str
    over_budget: bool
    needs_high_value_confirmation: bool
    subtotal: int
    discount: int
    delivery_fee: int
    platform_fee: int
    gst: int
    payable: int
    promo_code: str


class OrderOut(BaseModel):
    order_id: int
    status: str
    items: list[CartItemOut]
    total: int


mcp = MCPServer("Twiggy")


def run(ctx: Context, function, *args, **kwargs):
    header = (ctx.headers or {}).get("authorization", "")
    with Session() as db:
        user = user_from_token(db, header.removeprefix("Bearer "))
        if not user:
            raise ToolError("UNAUTHORIZED: invalid token")
        try:
            return function(db, user, *args, **kwargs)
        except core.Blocked as e:
            raise ToolError(f"{e.code}: {e.message}")


@mcp.tool()
def search_restaurants(ctx: Context, query: str = "", cuisine: str = "",
                       max_price: int | None = None, min_rating: float = 0,
                       max_eta: int | None = None, min_spice: int = 1,
                       veg_only: bool = False) -> SearchOut:
    """Find open restaurants and dishes safe for this user. query matches dish
    names, max_price is rupees per dish, max_eta is minutes, min_spice is 1-5."""
    found = run(ctx, core.search, query=query, cuisine=cuisine, max_price=max_price,
                min_rating=min_rating, max_eta=max_eta, min_spice=min_spice, veg_only=veg_only)
    return SearchOut(restaurants=found)


@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> MenuOut:
    """Menu of one restaurant, showing only dishes safe for this user."""
    return MenuOut(**run(ctx, core.get_menu, restaurant_id))


@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1,
                clear_cart: bool = False, set_quantity: bool = False) -> CartOut:
    """Add to a dish's quantity (negative reduces it). For "make it two" use
    set_quantity=true, so quantity is the final number. Set clear_cart only
    after the user agrees to empty the cart."""
    return CartOut(**run(ctx, core.add_to_cart, dish_id, quantity, clear_cart, set_quantity))


@mcp.tool()
def view_cart(ctx: Context) -> CartOut:
    """Show the cart."""
    return CartOut(**run(ctx, core.view_cart))


@mcp.tool()
def preview_order(ctx: Context, max_total: int | None = None,
                  promo_code: str = "") -> PreviewOut:
    """Preview the order and get a confirmation id. Pass max_total if the user
    gave a spending limit. Promo codes: WELCOME50, TWIGGY10. Show the preview and wait for the user's yes."""
    return PreviewOut(**run(ctx, core.preview_order, max_total, promo_code))


@mcp.tool()
def place_order(ctx: Context, confirmation_id: str,
                confirm_high_value: bool = False) -> OrderOut:
    """Place the order, only after the user says yes to the preview. Above
    2000 rupees, ask a second time before setting confirm_high_value."""
    return OrderOut(**run(ctx, core.place_order, confirmation_id, confirm_high_value))


@mcp.tool()
def track_order(ctx: Context, order_id: int) -> OrderOut:
    """Current status of an order."""
    return OrderOut(**run(ctx, core.track_order, order_id))


@mcp.tool()
def cancel_order(ctx: Context, order_id: int) -> OrderOut:
    """Cancel an order that is not yet being prepared."""
    return OrderOut(**run(ctx, core.cancel_order, order_id))


class AddonsOut(BaseModel):
    dishes: list[DishOut]


class PastOrder(OrderOut):
    stars: int | None = None


class UsualOut(BaseModel):
    name: str
    times: int


class HistoryOut(BaseModel):
    orders: list[PastOrder]
    usual: list[UsualOut]


class RatingOut(BaseModel):
    order_id: int
    stars: int


@mcp.tool()
def get_addons(ctx: Context) -> AddonsOut:
    """Suggested extras for the current cart."""
    return AddonsOut(dishes=run(ctx, core.addons))


@mcp.tool()
def order_history(ctx: Context) -> HistoryOut:
    """Past orders, ratings and the user's most ordered dishes."""
    return HistoryOut(**run(ctx, core.history))


@mcp.tool()
def reorder(ctx: Context, order_id: int) -> CartOut:
    """Replace the cart with a past order. Ask the user first."""
    return CartOut(**run(ctx, core.reorder, order_id))


@mcp.tool()
def rate_order(ctx: Context, order_id: int, stars: int) -> RatingOut:
    """Rate a delivered order from 1 to 5, only with the user's rating."""
    return RatingOut(**run(ctx, core.rate_order, order_id, stars))