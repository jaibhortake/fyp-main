"""Battery registry: lets a pilot name packs and record capacity / notes.

Health and cycle stats still come from flight logs (/api/analytics/battery-health);
this registry only adds user-supplied metadata, matched to flights by serial.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import auth, models, schemas
from app.database import get_db

router = APIRouter()


def _get_battery_or_404(battery_id: int, user: models.User, db: Session) -> models.Battery:
    battery = db.query(models.Battery).filter(
        models.Battery.id == battery_id,
        models.Battery.owner_id == user.id,
    ).first()
    if not battery:
        raise HTTPException(status_code=404, detail="Battery not found")
    return battery


@router.get("", response_model=List[schemas.BatteryOut])
def list_batteries(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    return (
        db.query(models.Battery)
        .filter(models.Battery.owner_id == current_user.id)
        .order_by(models.Battery.serial)
        .all()
    )


@router.post("", response_model=schemas.BatteryOut, status_code=201)
def create_battery(
    payload: schemas.BatteryCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    serial = payload.serial.strip()
    if not serial:
        raise HTTPException(status_code=422, detail="Serial must not be blank")
    exists = db.query(models.Battery).filter(
        models.Battery.owner_id == current_user.id,
        models.Battery.serial == serial,
    ).first()
    if exists:
        raise HTTPException(status_code=409, detail="A battery with this serial is already registered")
    battery = models.Battery(
        owner_id=current_user.id,
        serial=serial,
        label=payload.label.strip(),
        capacity_mah=payload.capacity_mah,
        notes=payload.notes,
    )
    db.add(battery)
    db.commit()
    db.refresh(battery)
    return battery


@router.patch("/{battery_id}", response_model=schemas.BatteryOut)
def update_battery(
    battery_id: int,
    payload: schemas.BatteryUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    battery = _get_battery_or_404(battery_id, current_user, db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(battery, field, value.strip() if field == "label" else value)
    db.commit()
    db.refresh(battery)
    return battery


@router.delete("/{battery_id}", status_code=204)
def delete_battery(
    battery_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    # Only removes the registry entry; flights that used this pack are untouched.
    db.delete(_get_battery_or_404(battery_id, current_user, db))
    db.commit()
