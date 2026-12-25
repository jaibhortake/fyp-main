import io
from reportlab.pdfgen import canvas
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import models, auth
from app.database import get_db
from app.analytics import compute_overview, detect_anomalies, compute_battery_health

router = APIRouter()


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    flights = db.query(models.Flight).filter(
        models.Flight.owner_id == current_user.id
    ).all()
    return compute_overview(flights)


@router.get("/flights/{flight_id}/anomalies")
def flight_anomalies(
    flight_id: int,
    statistical: bool = False,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """``?statistical=true`` additionally runs the robust-outlier and
    altitude-drop-rate detectors alongside the original fixed-threshold rules."""
    flight = db.query(models.Flight).filter(
        models.Flight.id == flight_id,
        models.Flight.owner_id == current_user.id,
    ).first()
    if not flight:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Flight not found")
    return detect_anomalies(flight.telemetry or [], include_statistical=statistical)


@router.get("/battery-health")
def battery_health(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    flights = db.query(models.Flight).filter(
        models.Flight.owner_id == current_user.id
    ).all()
    results = compute_battery_health(flights)
    # Use the pilot's own name for a pack when they've registered one.
    labels = {
        b.serial: b.label
        for b in db.query(models.Battery).filter(models.Battery.owner_id == current_user.id)
        if b.label
    }
    for r in results:
        r["label"] = labels.get(r["serial"], r["label"])
    return results


@router.get("/report/pdf")
def export_analytics_report_pdf(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    flights = db.query(models.Flight).filter(
        models.Flight.owner_id == current_user.id
    ).all()
    overview = compute_overview(flights)

    packet = io.BytesIO()
    can = canvas.Canvas(packet)
    can.setFont("Helvetica-Bold", 16)
    can.drawString(50, 800, "DroneVault Analytics Report")

    y = 760

    def line(x, text, font=("Helvetica", 12), step=20):
        """Draw one line, starting a new page when we reach the bottom margin."""
        nonlocal y
        if y < 60:
            can.showPage()
            y = 800
        can.setFont(*font)
        can.drawString(x, y, text)
        y -= step

    lines = [
        f"Total Missions: {overview.get('total_flights', 0)}",
        f"Total Airtime (hr): {overview.get('total_duration_hr', 0)}",
        f"Total Range (km): {overview.get('total_distance_km', 0)}",
        f"Altitude Record (m): {overview.get('max_alt_ever_m', 0)}",
        f"Top Speed (m/s): {overview.get('max_speed_ever_ms', 0)}",
        f"Average Flight Time (min): {overview.get('avg_duration_min', 0)}",
        f"Average Distance (km): {overview.get('avg_distance_km', 0)}",
    ]
    for text in lines:
        line(50, text)

    for title, key in (("Flights by Drone Model", "flights_by_drone"), ("Flights by Source", "flights_by_source")):
        y -= 10
        line(50, title, font=("Helvetica-Bold", 14))
        for name, count in overview.get(key, {}).items():
            line(70, f"- {name}: {count}")

    can.save()

    return StreamingResponse(
        iter([packet.getvalue()]),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="analytics_report.pdf"'}
    )
