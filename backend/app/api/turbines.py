from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.database import get_db
from app.crud import crud
from app import schemas

router = APIRouter(prefix="/api/turbines", tags=["turbines"])


@router.get("", response_model=dict)
async def list_turbines(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    items, total = await crud.list_turbines(db, skip=skip, limit=limit)
    return {
        "total": total,
        "page": skip // limit + 1,
        "page_size": limit,
        "items": [schemas.Turbine.model_validate(item) for item in items]
    }


@router.get("/{turbine_code}", response_model=schemas.Turbine)
async def get_turbine(turbine_code: str, db: AsyncSession = Depends(get_db)):
    turbine = await crud.get_turbine_by_code(db, turbine_code)
    if not turbine:
        raise HTTPException(status_code=404, detail="Turbine not found")
    return turbine


@router.post("", response_model=schemas.Turbine, status_code=status.HTTP_201_CREATED)
async def create_turbine(obj_in: schemas.TurbineCreate, db: AsyncSession = Depends(get_db)):
    existing = await crud.get_turbine_by_code(db, obj_in.turbine_code)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Turbine with this code already exists"
        )
    turbine = await crud.create_turbine(db, obj_in)
    await db.commit()
    return turbine


@router.get("/{turbine_id}/blades", response_model=List[schemas.Blade])
async def list_blades(turbine_id: int, db: AsyncSession = Depends(get_db)):
    blades = await crud.list_blades(db, turbine_id=turbine_id)
    return blades


@router.post("/blades", response_model=schemas.Blade, status_code=status.HTTP_201_CREATED)
async def create_blade(obj_in: schemas.BladeCreate, db: AsyncSession = Depends(get_db)):
    blade = await crud.get_or_create_blade(db, obj_in)
    await db.commit()
    return blade
