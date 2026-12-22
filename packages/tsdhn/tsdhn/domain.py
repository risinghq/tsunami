from datetime import UTC, datetime
from enum import Enum
from typing import Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from tsdhn.coasts import load_coasts
from tsdhn.stations import load_stations

# The legacy pipeline draws PDF maps. The forecast writes grids for a web map.
type Model = Literal["legacy", "forecast"]

JobKind = Literal["wave", "flood"]
"""A part of a run that a worker claims on its own.

A `wave` job computes the source, the arrival times and the wave. A `flood` job
floods the coast the input names. Neither reads the other's files.
"""

Datum = Literal["msl", "mhw"]


class Mechanism(BaseModel):
    """A fault plane in degrees, in the Aki and Richards convention."""

    strike: float = Field(ge=0, le=360)
    dip: float = Field(gt=0, le=90)
    rake: float = Field(ge=-180, le=180)


class JobStatus(Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


MAX_POINTS = 5
# A point must lie inside the box the stations span, so it never widens the
# forecast's domain and coarsens its grid. The web form
# (apps/web/src/lib/schema/earthquake.ts) derives the same box.
_STATIONS = load_stations()
POINT_LAT = (min(s.lat for s in _STATIONS), max(s.lat for s in _STATIONS))
POINT_LON = (min(s.lon for s in _STATIONS), max(s.lon for s in _STATIONS))


class Point(BaseModel):
    """A place someone wants reported beside the stations. It has no tide gauge."""

    name: str = Field(min_length=1, max_length=40)
    lat: float = Field(ge=POINT_LAT[0], le=POINT_LAT[1])
    lon: float = Field(ge=POINT_LON[0], le=POINT_LON[1])

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class Flood(BaseModel):
    """A coast to flood after the forecast, and the elevation model of its land.

    datum is the still sea the wave rides on: mean sea level, or the mean high
    water of the coast's tide gauge. Inputs stored before the choice existed
    name none, and ran at mean sea level.
    """

    coast: str
    terrain: str
    datum: Datum = "msl"

    @model_validator(mode="after")
    def in_catalogue(self) -> Self:
        coasts = load_coasts()
        if self.coast not in coasts:
            raise ValueError(f"no coast {self.coast}; there is {', '.join(coasts)}")
        terrains = coasts[self.coast].terrains
        if self.terrain not in terrains:
            raise ValueError(
                f"{self.coast} has no terrain {self.terrain}; "
                f"it has {', '.join(terrains)}"
            )
        return self


class EarthquakeInput(BaseModel):
    Mw: float
    h: float
    lat0: float
    lon0: float
    origin: AwareDatetime
    # A measured plane, such as a moment tensor's. Without one the fault comes
    # from the mecfoc table and thrusts.
    mechanism: Mechanism | None = None
    points: list[Point] = Field(default_factory=list, max_length=MAX_POINTS)
    flood: Flood | None = None

    @field_validator("lon0")
    @classmethod
    def convert_longitude(cls, v: float) -> float:
        return v - 360 if v > 0 else v

    @field_validator("points")
    @classmethod
    def distinct_names(cls, v: list[Point]) -> list[Point]:
        # Results are keyed by name, so a point may not repeat a station's.
        taken = {s.name.casefold() for s in load_stations()}
        for point in v:
            key = point.name.casefold()
            if key in taken:
                raise ValueError(f"the name {point.name} is already in use")
            taken.add(key)
        return v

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
