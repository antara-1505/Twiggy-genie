
import json
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal, Base, engine
from app.models.models import Restaurant, Dish


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset"


def load_json(filename):
    path = DATASET / filename

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def seed_database():
    restaurants_data = load_json("restaurants.json")
    dishes_data = load_json("dishes.json")

    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        existing_restaurants = set(
            db.scalars(
                select(Restaurant.id)
            ).all()
        )

        existing_dishes = set(
            db.scalars(
                select(Dish.id)
            ).all()
        )

        for item in restaurants_data:
            if item["id"] in existing_restaurants:
                continue

            restaurant = Restaurant(
                id=item["id"],
                name=item["name"],
                city=item["city"],
                cuisine=item["cuisine"],
                description=item["description"],
                latitude=item["lat"],
                longitude=item["lng"],
                rating=item["rating"],
                open_hours=item["open_hours"],
                is_open=item["is_open"],
                price_band=item["price_band"]
            )

            db.add(restaurant)

        db.flush()

        restaurant_ids = set(
            db.scalars(
                select(Restaurant.id)
            ).all()
        )

        for item in dishes_data:
            if item["id"] in existing_dishes:
                continue

            if item["restaurant_id"] not in restaurant_ids:
                raise ValueError(
                    f"Unknown restaurant: {item['restaurant_id']}"
                )

            dish = Dish(
                id=item["id"],
                restaurant_id=item["restaurant_id"],
                name=item["name"],
                veg_type=item["veg_type"],
                jain_friendly=item["jain_friendly"],
                spice_level=item["spice_level"],
                allergens=item["allergens"],
                price=item["price"],
                prep_minutes=item["prep_minutes"],
                rating=item["rating"]
            )

            db.add(dish)

        db.commit()

        restaurant_count = db.query(
            Restaurant
        ).count()

        dish_count = db.query(
            Dish
        ).count()

        print("Seed completed successfully")
        print("Restaurants:", restaurant_count)
        print("Dishes:", dish_count)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
