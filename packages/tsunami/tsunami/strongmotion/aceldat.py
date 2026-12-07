"""Read IGP's national accelerometer network through ACELDAT.

ACELDAT (https://www.igp.gob.pe/servicios/aceldat-peru/) is the web app over
IGP's Red Acelerométrica Nacional. Its API answers JSON to a POST with no key:
the events of a year, the stations that recorded an event, and each station's
acceleration as text. IGP lists an event once it has processed its records,
which so far means M4.5 and above. No licence is published; IGP's permission
covers republishing values derived from these records.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.strongmotion.record import Record

SERVICE = "https://www.igp.gob.pe/servicios/api-acelerometrica/ran"
EVENTS = f"{SERVICE}/breadcrumbevents"
STATIONS = f"{SERVICE}/breadcrumbstations2"
# The month field counts from 0; 20 asks for every month of the year.
WHOLE_YEAR = 20
CM = 0.01


@dataclass(frozen=True)
class Event:
    """An earthquake as IGP catalogues it: number, origin in UTC and hypocentre.

    `number` is IGP's event number, such as 20260847. `depth` is in metres.
    """

    number: int
    origin: np.datetime64
    lon: float
    lat: float
    depth: float
    magnitude: float

    @property
    def stamp(self) -> str:
        """Return the origin as ACELDAT names it in addresses: 20261205_215535."""
        text = str(self.origin.astype("datetime64[s]"))
        return text.replace("-", "").replace(":", "").replace("T", "_")


@dataclass(frozen=True)
class Station:
    """A station that recorded an event.

    `kind` is `acc` for an accelerometer site and `sis` for a broadband
    seismic site, whose accelerometer channel carries an `A` after the code.
    """

    network: str
    code: str
    name: str
    lon: float
    lat: float
    kind: str

    @property
    def channel(self) -> str:
        return f"{self.code}A" if self.kind == "sis" else self.code


def events_query(year: int) -> bytes:
    """Return the body that asks EVENTS for every event of year."""
    return json.dumps({"mes": WHOLE_YEAR, "paginacion": -1, "year": year}).encode()


def read_events(path: Path) -> list[Event]:
    """Read an EVENTS answer, newest first as the service lists them."""
    return [
        Event(
            number=int(item["num"]),
            origin=np.datetime64(
                _day_first(item["fec"]),
                "s",
            ),
            lon=float(item["pos"]["coordinates"][0]),
            lat=float(item["pos"]["coordinates"][1]),
            depth=float(item["pro"]) * 1000.0,
            magnitude=float(item["mag"]),
        )
        for item in json.loads(path.read_text(encoding="utf-8"))["events"]
    ]


def stations_query(event: Event) -> bytes:
    """Return the body that asks STATIONS for the stations of event."""
    return json.dumps({"datetime": event.stamp}).encode()


def read_stations(path: Path) -> list[Station]:
    """Read a STATIONS answer in the order IGP ranks the stations."""
    answer = json.loads(path.read_text(encoding="utf-8"))
    return [
        Station(
            network=item["net"],
            code=item["cod"],
            name=item["nom"],
            lon=float(item["pos"]["coordinates"][0]),
            lat=float(item["pos"]["coordinates"][1]),
            kind=item["typ"],
        )
        for item in sorted(answer["stats"], key=lambda item: item["order"])
    ]


def record_url(event: Event, station: Station) -> str:
    """Return the address of a station's acceleration for event."""
    name = f"{event.number}_{event.stamp}_{station.channel}_{station.network}"
    return f"{SERVICE}/file/{name}.txt"


def report_url(event: Event) -> str:
    """Return the address of IGP's PDF report, which exists for M4.5 and above."""
    return f"{SERVICE}/file/{event.number}_{event.stamp}.pdf"


def read_record(path: Path) -> Record:
    """Read a station's acceleration file into a record in m/s².

    The file holds a header of `KEY : value` lines in numbered sections, then
    one row of Z, N and E samples per instant in cm/s², corrected for the
    instrument and the baseline. The row count must match the header's, which
    catches a file cut short. The header's PGA row is not checked: IGP does
    not always take it from the whole trace, and event 20260847's QNJLA
    samples exceed it on Z and N.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.split() == ["Z", "N", "E"])
    header = _sections(lines[:start])
    station, recording = header["1"], header["3"]
    if recording["UNIDADES"] != "cm/s2":
        raise ValueError(f"{path.name} is in {recording['UNIDADES']}, not cm/s2")
    samples = np.loadtxt(lines[start + 1 :], ndmin=2) * CM
    count = int(recording["NUMERO DE MUESTRAS"])
    if samples.shape != (count, 3):
        raise ValueError(
            f"{path.name} holds {samples.shape[0]} rows of {samples.shape[1]}, "
            f"not the {count} rows of 3 its header gives"
        )
    return Record(
        station=station["CODIGO"],
        lon=float(station["LONGITUD"]),
        lat=float(station["LATITUD"]),
        start=np.datetime64(
            recording["TIEMPO DE INICIO"].removesuffix(" UTC").replace("/", "-"), "ms"
        ),
        step=1.0 / float(recording["MUESTREO"].split()[0]),
        vertical=samples[:, 0],
        north=samples[:, 1],
        east=samples[:, 2],
    )


def _sections(lines: list[str]) -> dict[str, dict[str, str]]:
    """Group a header's `KEY : value` lines under their section numbers."""
    sections: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in lines:
        head = line.partition(". ")[0]
        if head.isdigit() and ":" not in line:
            current = sections.setdefault(head, {})
        elif ":" in line:
            key, _, value = line.partition(":")
            current[key.strip()] = value.strip()
    return sections


def _day_first(text: str) -> str:
    """Turn ACELDAT's `05-12-2026 21:55:35` into ISO 8601."""
    day, clock = text.split()
    d, m, y = day.split("-")
    return f"{y}-{m}-{d}T{clock}"
