
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    String,
    Integer,
    Float,
    Boolean,
    ForeignKey,
    DateTime,
    Text,
    JSON,
    UniqueConstraint,
    Index
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship
)

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


def new_uuid():
    return str(uuid4())


# ----------------------------------
# USERS
# ----------------------------------

class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True
    )

    password_hash: Mapped[str] = mapped_column(
        String(255)
    )

    city: Mapped[str] = mapped_column(
        String(100),
        index=True
    )

    diet: Mapped[str] = mapped_column(
        String(20)
    )

    allergens: Mapped[list] = mapped_column(
        JSON,
        default=list
    )

    default_budget: Mapped[int] = mapped_column(
        Integer,
        default=500
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow
    )

    addresses = relationship(
        "Address",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    carts = relationship(
        "Cart",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    orders = relationship(
        "Order",
        back_populates="user"
    )


# ----------------------------------
# ADDRESSES
# ----------------------------------

class Address(Base):
    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        index=True
    )

    address_text: Mapped[str] = mapped_column(
        Text
    )

    latitude: Mapped[float] = mapped_column(
        Float
    )

    longitude: Mapped[float] = mapped_column(
        Float
    )

    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    user = relationship(
        "User",
        back_populates="addresses"
    )


# ----------------------------------
# RESTAURANTS
# ----------------------------------

class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(255)
    )

    city: Mapped[str] = mapped_column(
        String(100),
        index=True
    )

    cuisine: Mapped[str] = mapped_column(
        String(100),
        index=True
    )

    description: Mapped[str] = mapped_column(
        Text
    )

    latitude: Mapped[float] = mapped_column(
        Float
    )

    longitude: Mapped[float] = mapped_column(
        Float
    )

    rating: Mapped[float] = mapped_column(
        Float
    )

    open_hours: Mapped[str] = mapped_column(
        String(50)
    )

    is_open: Mapped[bool] = mapped_column(
        Boolean,
        default=True
    )

    price_band: Mapped[int] = mapped_column(
        Integer
    )

    dishes = relationship(
        "Dish",
        back_populates="restaurant",
        cascade="all, delete-orphan"
    )


# ----------------------------------
# DISHES
# ----------------------------------

class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"),
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(255)
    )

    veg_type: Mapped[str] = mapped_column(
        String(20),
        index=True
    )

    jain_friendly: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    spice_level: Mapped[int] = mapped_column(
        Integer
    )

    allergens: Mapped[list] = mapped_column(
        JSON,
        default=list
    )

    price: Mapped[int] = mapped_column(
        Integer
    )

    prep_minutes: Mapped[int] = mapped_column(
        Integer
    )

    rating: Mapped[float] = mapped_column(
        Float
    )

    restaurant = relationship(
        "Restaurant",
        back_populates="dishes"
    )


# ----------------------------------
# CARTS
# ----------------------------------

class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        index=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id")
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="ACTIVE"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow
    )

    user = relationship(
        "User",
        back_populates="carts"
    )

    items = relationship(
        "CartItem",
        back_populates="cart",
        cascade="all, delete-orphan"
    )


# ----------------------------------
# CART ITEMS
# ----------------------------------

class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    cart_id: Mapped[str] = mapped_column(
        ForeignKey("carts.id"),
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id")
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1
    )

    unit_price: Mapped[int] = mapped_column(
        Integer
    )

    cart = relationship(
        "Cart",
        back_populates="items"
    )

    dish = relationship("Dish")

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "dish_id",
            name="uq_cart_dish"
        ),
    )


# ----------------------------------
# ORDERS
# ----------------------------------

class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        index=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id")
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="PLACED"
    )

    total: Mapped[int] = mapped_column(
        Integer
    )

    address_snapshot: Mapped[dict] = mapped_column(
        JSON
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow
    )

    user = relationship(
        "User",
        back_populates="orders"
    )

    items = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan"
    )

    events = relationship(
        "OrderEvent",
        back_populates="order",
        cascade="all, delete-orphan"
    )


# ----------------------------------
# ORDER ITEMS
# ----------------------------------

class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id"),
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        String(20)
    )

    dish_name: Mapped[str] = mapped_column(
        String(255)
    )

    quantity: Mapped[int] = mapped_column(
        Integer
    )

    unit_price: Mapped[int] = mapped_column(
        Integer
    )

    order = relationship(
        "Order",
        back_populates="items"
    )


# ----------------------------------
# ORDER EVENTS
# ----------------------------------

class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id"),
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(30)
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow
    )

    order = relationship(
        "Order",
        back_populates="events"
    )


# ----------------------------------
# ORDER CONFIRMATIONS
# ----------------------------------

class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=new_uuid
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        index=True
    )

    cart_id: Mapped[str] = mapped_column(
        ForeignKey("carts.id")
    )

    cart_snapshot: Mapped[dict] = mapped_column(
        JSON
    )

    total: Mapped[int] = mapped_column(
        Integer
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    used: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow
    )
