"""Seeds the asset-category taxonomy. Reference data only - no fetching, no automation."""
import json
import os

from sqlalchemy.orm import Session

from app.models.asset_category import AssetCategory

_DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "asset_categories.json")


def seed_asset_categories(db: Session) -> dict:
    with open(_DATA_PATH, "r", encoding="utf-8") as f:
        rows = json.load(f)

    inserted = 0
    for row in rows:
        existing = db.query(AssetCategory).filter(
            AssetCategory.category_code == row["category_code"]
        ).first()
        if existing is not None:
            continue
        db.add(AssetCategory(
            category_code=row["category_code"],
            category_name=row["category_name"],
            description=row["description"],
            queryability=row["queryability"],
            example_sources=row.get("example_sources"),
            notes=row.get("notes"),
        ))
        inserted += 1
    if inserted:
        db.commit()
    return {"inserted": inserted, "total_in_seed_file": len(rows)}
