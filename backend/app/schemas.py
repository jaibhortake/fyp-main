from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, EmailStr, Field


# ── Auth ──────────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    # bcrypt only uses the first 72 bytes, so cap length there
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    id: int
    email: str
    username: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    username: str
    password: str


# ── Flights ───────────────────────────────────────────────────────────────────

class GpsPoint(BaseModel):
    lat: float
    lon: float
    alt: float
    t: int  # seconds from start


class TelemetrySample(BaseModel):
    t: int
    alt_m: float
    speed_ms: float
    batt_pct: float
    rc_signal: float
    video_signal: float
    gps_signal: float
    heading_deg: float
    dist_home_m: float
    temp_c: float


class FlightTag(BaseModel):
    label: str
    kind: str  # night | speed | warn | normal | ok


class FlightCreate(BaseModel):
    drone_model: str
    battery_serial: Optional[str] = None
    date: datetime
    duration_sec: int
    distance_km: float
    max_alt_m: float
    max_speed_ms: float
    batt_start_pct: int
    batt_end_pct: int
    home_lat: Optional[float] = None
    home_lon: Optional[float] = None
    notes: Optional[str] = ""
    tags: List[FlightTag] = []
    raw_path: List[GpsPoint] = []
    telemetry: List[TelemetrySample] = []


class FlightOut(FlightCreate):
    id: int
    owner_id: int
    mission_id: str
    source: str
    created_at: datetime
    # Set only on upload: mission_id of an existing flight that looks identical
    duplicate_of: Optional[str] = None

    model_config = {"from_attributes": True}


class FlightUpdate(BaseModel):
    """Partial update – only fields that are sent are changed."""
    notes: Optional[str] = Field(default=None, max_length=10_000)
    tags: Optional[List[FlightTag]] = None


class FlightSummary(BaseModel):
    id: int
    mission_id: str
    drone_model: str
    date: datetime
    duration_sec: int
    distance_km: float
    max_alt_m: float
    batt_end_pct: int
    source: str
    tags: List[Any]

    model_config = {"from_attributes": True}


# ── Analytics ─────────────────────────────────────────────────────────────────

class OverviewStats(BaseModel):
    total_flights: int
    total_duration_hr: float
    total_distance_km: float
    max_alt_ever_m: float
    avg_duration_min: float
    avg_distance_km: float
    flights_by_drone: dict
    flights_by_month: dict


class BatteryHealthOut(BaseModel):
    serial: str
    label: str
    health_pct: float
    cycle_count: int
    avg_end_pct: float
    flights_count: int


# ── Batteries (user-managed registry) ─────────────────────────────────────────

class BatteryCreate(BaseModel):
    serial: str = Field(min_length=1, max_length=64)
    label: str = Field(default="", max_length=64)
    capacity_mah: int = Field(default=0, ge=0, le=100_000)
    notes: str = Field(default="", max_length=2_000)


class BatteryUpdate(BaseModel):
    """Partial update – the serial is the pack's identity and can't change."""
    label: Optional[str] = Field(default=None, max_length=64)
    capacity_mah: Optional[int] = Field(default=None, ge=0, le=100_000)
    notes: Optional[str] = Field(default=None, max_length=2_000)


class BatteryOut(BaseModel):
    id: int
    serial: str
    label: Optional[str] = ""
    capacity_mah: Optional[int] = 0
    notes: Optional[str] = ""
    created_at: datetime

    model_config = {"from_attributes": True}
