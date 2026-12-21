from typing import Literal

from pydantic import BaseModel

from tsdhn.domain import CalculationResponse, Mechanism, TsunamiTravelResponse

__all__ = ["Fault", "ForecastSummary", "QuakeSummary", "Source", "Trigger"]


class QuakeSummary(BaseModel):
    """An earthquake IGP's accelerometers recorded, and its shaking map.

    `number` is IGP's event number. Depth is in metres and PGA in m/s².
    `stations` counts the stations IGP lists for the event and `records` the
    records the map is conditioned on. `files` names the map's files; it is
    empty when the map failed, and `error` says why.
    """

    number: int
    origin: str
    lon: float
    lat: float
    depth: float
    magnitude: float
    regime: str | None = None
    stations: int = 0
    records: int = 0
    largest_intensity: float | None = None
    largest_pga: float | None = None
    files: list[str] = []
    error: str | None = None
    mapped_at: str


Fault = Literal["usgs", "table"]
Source = Literal["usgs", "igp"]


class Trigger(BaseModel):
    """Why the forecast ran: the catalogue that listed the earthquake, and the
    magnitude, depth in kilometres and distance to the sea in kilometres it
    passed the thresholds with. `sea` is 0 for an epicentre under the sea.
    """

    source: Source
    magnitude: float
    depth: float
    sea: float


class ForecastSummary(BaseModel):
    """The tsunami forecast run on its own for a large offshore or coastal
    earthquake.

    `event` is the USGS event id, or `igp{number}` for an earthquake only IGP
    lists. Depth is in kilometres. `fault` says where the fault plane came
    from: `usgs` for the moment tensor in `mechanism`, `table` for the mecfoc
    table's, used until USGS publishes one. `simulation_id` names the compute
    job. `files` names the forecast's outputs once the job completes; `error`
    says why a job failed. Forecasts stored before triggers have none.
    """

    event: str
    origin: str
    lon: float
    lat: float
    depth: float
    magnitude: float
    magnitude_type: str
    place: str
    fault: Fault
    mechanism: Mechanism | None = None
    simulation_id: str
    status: str
    calculation: CalculationResponse | None = None
    travel_times: TsunamiTravelResponse | None = None
    files: list[str] = []
    error: str | None = None
    trigger: Trigger | None = None
    updated_at: str
