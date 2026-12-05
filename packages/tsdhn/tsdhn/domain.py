from datetime import UTC, datetime
from enum import Enum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, field_validator

# The legacy pipeline draws PDF maps. The forecast writes grids for a web map.
type Model = Literal["legacy", "forecast"]


class JobStatus(Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EarthquakeInput(BaseModel):
    Mw: float
    h: float
    lat0: float
    lon0: float
    origin: AwareDatetime

    @field_validator("lon0")
    @classmethod
    def convert_longitude(cls, v: float) -> float:
        return v - 360 if v > 0 else v

    @field_validator("origin")
    @classmethod
    def in_utc(cls, v: datetime) -> datetime:
        return v.astimezone(UTC)


class CalculationResponse(BaseModel):
    length: float
    width: float
    dislocation: float
    seismic_moment: float
    tsunami_warning: str
    distance_to_coast: float
    azimuth: float
    dip: float
    epicenter_location: str
    rectangle_parameters: dict[str, float]
    rectangle_corners: list[dict[str, float]]


class TsunamiTravelResponse(BaseModel):
    """The first wave's arrival at each port, in UTC, and its distance in km."""

    arrival_times: dict[str, AwareDatetime]
    distances: dict[str, float]
