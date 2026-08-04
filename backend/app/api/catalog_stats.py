from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.service import get_current_user
from app.deps import get_db
from app.models.catalog import Copy, CopyStatus, DigitalResource, Item
from app.schemas.catalog import CatalogStatsOut

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/stats", response_model=CatalogStatsOut)
def get_catalog_stats(db: Session = Depends(get_db), _current=Depends(get_current_user)) -> CatalogStatsOut:
    total_items = db.execute(select(func.count(Item.id))).scalar_one()
    total_copies = db.execute(select(func.count(Copy.id))).scalar_one()
    available_copies = db.execute(
        select(func.count(Copy.id)).where(Copy.status == CopyStatus.available)
    ).scalar_one()
    total_digital_resources = db.execute(select(func.count(DigitalResource.id))).scalar_one()

    return CatalogStatsOut(
        total_items=total_items,
        total_copies=total_copies,
        available_copies=available_copies,
        total_digital_resources=total_digital_resources,
    )
