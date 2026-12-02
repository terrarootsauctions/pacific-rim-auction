from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.asset_category import AssetCategory

router = APIRouter(prefix="/asset-categories", tags=["asset-categories"])


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    rows = db.query(AssetCategory.queryability).all()
    out = {}
    for (q,) in rows:
        out[q] = out.get(q, 0) + 1
    return {"total": len(rows), "by_queryability": out}


@router.get("/")
def list_categories(queryability: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(AssetCategory)
    if queryability:
        q = q.filter(AssetCategory.queryability == queryability)
    return [
        {c.name: getattr(r, c.name) for c in AssetCategory.__table__.columns}
        for r in q.order_by(AssetCategory.category_code)
    ]
