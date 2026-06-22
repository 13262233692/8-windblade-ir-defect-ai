from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.database import get_db
from app.crud import crud
from app import schemas
from app.models import DefectStatus, ReviewLabel, ModelDetection

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


@router.post("", response_model=schemas.ReviewLabel, status_code=status.HTTP_201_CREATED)
async def create_review_label(
    obj_in: schemas.ReviewLabelCreate,
    db: AsyncSession = Depends(get_db)
):
    image = await crud.get_image(db, obj_in.image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    if obj_in.detection_id:
        detection = await crud.get_detection(db, obj_in.detection_id)
        if not detection or detection.image_id != obj_in.image_id:
            raise HTTPException(status_code=400, detail="Detection not found for this image")
        
        if obj_in.bbox_x is None:
            obj_in.bbox_x = detection.bbox_x
        if obj_in.bbox_y is None:
            obj_in.bbox_y = detection.bbox_y
        if obj_in.bbox_width is None:
            obj_in.bbox_width = detection.bbox_width
        if obj_in.bbox_height is None:
            obj_in.bbox_height = detection.bbox_height
        if obj_in.thermal_anomaly_score is None:
            obj_in.thermal_anomaly_score = detection.thermal_anomaly_score
    
    if obj_in.bbox_x is not None:
        from app.services.inference_model import result_parser
        valid, error = result_parser.validate_bbox(
            obj_in.bbox_x, obj_in.bbox_y, obj_in.bbox_width, obj_in.bbox_height
        )
        if not valid:
            clamped = result_parser.clamp_bbox(
                obj_in.bbox_x, obj_in.bbox_y, obj_in.bbox_width, obj_in.bbox_height
            )
            obj_in.bbox_x, obj_in.bbox_y, obj_in.bbox_width, obj_in.bbox_height = clamped
    
    review = await crud.create_review_label(db, obj_in)
    await db.flush()
    await db.refresh(review)

    if review.defect_status == DefectStatus.NEEDS_RESHOOT:
        try:
            review_full = await crud.get_review_label_with_image(db, review.id)
            if review_full:
                await crud.create_reshoot_task(db, review_full)
        except Exception:
            pass

    await db.commit()
    await db.refresh(review)
    return review


@router.get("/{review_id}", response_model=schemas.ReviewLabel)
async def get_review_label(review_id: int, db: AsyncSession = Depends(get_db)):
    review = await crud.get_review_label(db, review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review label not found")
    return review


@router.patch("/{review_id}", response_model=schemas.ReviewLabel)
async def update_review_label(
    review_id: int,
    obj_in: schemas.ReviewLabelUpdate,
    db: AsyncSession = Depends(get_db)
):
    existing = await crud.get_review_label(db, review_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Review label not found")
    
    old_defect_status = existing.defect_status
    
    update_data = obj_in.model_dump(exclude_unset=True)
    bbox_fields = ["bbox_x", "bbox_y", "bbox_width", "bbox_height"]
    if any(f in update_data for f in bbox_fields):
        x = update_data.get("bbox_x", existing.bbox_x)
        y = update_data.get("bbox_y", existing.bbox_y)
        w = update_data.get("bbox_width", existing.bbox_width)
        h = update_data.get("bbox_height", existing.bbox_height)
        if x is not None and y is not None and w is not None and h is not None:
            from app.services.inference_model import result_parser
            valid, _ = result_parser.validate_bbox(x, y, w, h)
            if not valid:
                clamped = result_parser.clamp_bbox(x, y, w, h)
                update_data["bbox_x"], update_data["bbox_y"], update_data["bbox_width"], update_data["bbox_height"] = clamped
    
    updated = await crud.update_review_label(db, review_id, schemas.ReviewLabelUpdate(**update_data))
    await db.flush()

    if updated:
        old_was_reshoot = old_defect_status == DefectStatus.NEEDS_RESHOOT
        new_is_reshoot = updated.defect_status == DefectStatus.NEEDS_RESHOOT
        reviewer = update_data.get("reviewer_name") or "system"
        notes = update_data.get("reviewer_notes")

        if old_was_reshoot and not new_is_reshoot:
            await crud.cancel_reshoots_for_review(
                db, review_id, closed_by=reviewer, closure_notes=notes
            )

        if not old_was_reshoot and new_is_reshoot:
            try:
                review_full = await crud.get_review_label_with_image(db, review_id)
                if review_full:
                    await crud.create_reshoot_task(db, review_full)
            except Exception:
                pass

    await db.commit()
    return updated


@router.delete("/{review_id}", response_model=dict)
async def delete_review_label(review_id: int, db: AsyncSession = Depends(get_db)):
    existing = await crud.get_review_label(db, review_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Review label not found")
    
    await crud.delete_review_label(db, review_id)
    await db.commit()
    return {"success": True, "deleted_id": review_id}


@router.post("/{review_id}/confirm-defect", response_model=schemas.ReviewLabel)
async def confirm_defect(
    review_id: int,
    reviewer_name: str = "system",
    reviewer_notes: str = "",
    db: AsyncSession = Depends(get_db)
):
    existing = await crud.get_review_label(db, review_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Review label not found")
    
    old_defect_status = existing.defect_status
    
    update_data = schemas.ReviewLabelUpdate(
        defect_status=DefectStatus.CONFIRMED_DEFECT,
        reviewer_name=reviewer_name,
        reviewer_notes=reviewer_notes,
        overrides_detection=True
    )
    updated = await crud.update_review_label(db, review_id, update_data)
    await db.flush()

    if old_defect_status == DefectStatus.NEEDS_RESHOOT and updated:
        await crud.cancel_reshoots_for_review(
            db, review_id, closed_by=reviewer_name, closure_notes=reviewer_notes
        )

    await db.commit()
    return updated


@router.post("/{review_id}/mark-false-positive", response_model=schemas.ReviewLabel)
async def mark_false_positive(
    review_id: int,
    reviewer_name: str = "system",
    reviewer_notes: str = "",
    db: AsyncSession = Depends(get_db)
):
    existing = await crud.get_review_label(db, review_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Review label not found")
    
    old_defect_status = existing.defect_status
    
    update_data = schemas.ReviewLabelUpdate(
        defect_status=DefectStatus.FALSE_POSITIVE,
        reviewer_name=reviewer_name,
        reviewer_notes=reviewer_notes,
        overrides_detection=True
    )
    updated = await crud.update_review_label(db, review_id, update_data)
    await db.flush()

    if old_defect_status == DefectStatus.NEEDS_RESHOOT and updated:
        await crud.cancel_reshoots_for_review(
            db, review_id, closed_by=reviewer_name, closure_notes=reviewer_notes
        )

    await db.commit()
    return updated


@router.post("/{review_id}/mark-needs-reshoot", response_model=schemas.ReviewLabel)
async def mark_needs_reshoot(
    review_id: int,
    reviewer_name: str = "system",
    reviewer_notes: str = "",
    db: AsyncSession = Depends(get_db)
):
    existing = await crud.get_review_label(db, review_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Review label not found")
    
    old_defect_status = existing.defect_status
    
    update_data = schemas.ReviewLabelUpdate(
        defect_status=DefectStatus.NEEDS_RESHOOT,
        reviewer_name=reviewer_name,
        reviewer_notes=reviewer_notes
    )
    updated = await crud.update_review_label(db, review_id, update_data)
    await db.flush()

    if updated and old_defect_status != DefectStatus.NEEDS_RESHOOT:
        try:
            review_full = await crud.get_review_label_with_image(db, review_id)
            if review_full:
                await crud.create_reshoot_task(db, review_full)
        except Exception:
            pass

    await db.commit()
    return updated


@router.post("/batch-review", response_model=dict)
async def batch_perform_review(
    review_updates: List[dict],
    db: AsyncSession = Depends(get_db)
):
    results = {"updated": [], "failed": []}
    
    for item in review_updates:
        review_id = item.get("review_id")
        status = item.get("defect_status")
        reviewer_name = item.get("reviewer_name", "batch")
        notes = item.get("reviewer_notes", "")
        
        try:
            existing = await crud.get_review_label(db, review_id)
            if not existing:
                results["failed"].append({"review_id": review_id, "reason": "Not found"})
                continue
            
            old_defect_status = existing.defect_status
            
            update_data = schemas.ReviewLabelUpdate(
                defect_status=status,
                reviewer_name=reviewer_name,
                reviewer_notes=notes,
                overrides_detection=True
            )
            updated = await crud.update_review_label(db, review_id, update_data)
            await db.flush()

            if updated:
                old_was_reshoot = old_defect_status == DefectStatus.NEEDS_RESHOOT
                new_is_reshoot = updated.defect_status == DefectStatus.NEEDS_RESHOOT

                if old_was_reshoot and not new_is_reshoot:
                    await crud.cancel_reshoots_for_review(
                        db, review_id, closed_by=reviewer_name, closure_notes=notes
                    )

                if not old_was_reshoot and new_is_reshoot:
                    try:
                        review_full = await crud.get_review_label_with_image(db, review_id)
                        if review_full:
                            await crud.create_reshoot_task(db, review_full)
                    except Exception:
                        pass

            results["updated"].append(review_id)
        except Exception as e:
            results["failed"].append({"review_id": review_id, "reason": str(e)})
    
    await db.commit()
    return results


@router.post("/override-detection", response_model=schemas.ReviewLabel, status_code=201)
async def override_with_manual_annotation(
    detection_id: int,
    obj_in: schemas.ReviewLabelCreate,
    db: AsyncSession = Depends(get_db)
):
    detection = await crud.get_detection(db, detection_id)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
    
    obj_in.detection_id = detection_id
    obj_in.image_id = detection.image_id
    obj_in.overrides_detection = True
    obj_in.is_manual_annotation = True

    old_existing = await crud.get_review_label_by_detection(db, detection_id)
    old_was_reshoot = (
        old_existing.defect_status == DefectStatus.NEEDS_RESHOOT if old_existing else False
    )

    review = await crud.create_review_label(db, obj_in)
    await db.flush()
    await db.refresh(review)

    if old_was_reshoot:
        for rev in (old_existing, review):
            if rev and rev.id:
                await crud.cancel_reshoots_for_review(
                    db, rev.id, closed_by=obj_in.reviewer_name or "system"
                )

    if review.defect_status == DefectStatus.NEEDS_RESHOOT:
        try:
            review_full = await crud.get_review_label_with_image(db, review.id)
            if review_full:
                await crud.create_reshoot_task(db, review_full)
        except Exception:
            pass

    await db.commit()
    await db.refresh(review)
    return review
