"""Create the tables and load the dataset once."""

import json

from sqlalchemy import insert, select

from .config import DATASET_DIR
from .db import Base, SessionLocal, engine
from .models import Dish, Restaurant


def init_db() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Restaurant.id).limit(1)):
            return
        restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
        for r in restaurants:
            r["raw_description"] = r.pop("description")
        # One transaction: either the whole catalogue is there or none of it.
        db.execute(insert(Restaurant), restaurants)
        db.execute(insert(Dish), dishes)
        db.commit()
