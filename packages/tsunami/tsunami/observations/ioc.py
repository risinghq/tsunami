"""Read IOC Sea Level Station Monitoring Facility records.

The facility (https://www.ioc-sealevelmonitoring.org) serves raw tide-gauge
readings at one to five minutes with no key, which UHSLC's hourly products
cannot resolve a tsunami with. A station carries several sensors. `prs`
(pressure) and `rad` (radar) measure sea level, and others such as `bat`
report the battery.
"""

import json
from pathlib import Path

import numpy as np

from tsunami.observations.series import Series

SERVICE = "https://www.ioc-sealevelmonitoring.org/service.php"


def ioc_url(code: str, start: np.datetime64, end: np.datetime64) -> str:
    """Return the address of a station's readings from start to end, in JSON.

    The service answers up to about 45 days per request.
    """
    return (
        f"{SERVICE}?query=data&code={code}&timestart={start.astype('datetime64[s]')}"
        f"&timestop={end.astype('datetime64[s]')}&format=json"
    )


def read_ioc(path: Path, sensor: str = "prs") -> Series:
    """Read one sensor from a station's JSON readings, in metres."""
    readings = json.loads(path.read_text())
    chosen = [r for r in readings if r["sensor"] == sensor and r["slevel"] is not None]
    if not chosen:
        found = sorted({r["sensor"] for r in readings})
        raise ValueError(f"no {sensor!r} readings in {path.name}; found {found}")
    time = np.array(
        [r["stime"].strip().replace(" ", "T") for r in chosen], dtype="datetime64[s]"
    )
    height = np.array([float(r["slevel"]) for r in chosen])
    order = np.argsort(time, kind="stable")
    time, height = time[order], height[order]
    first = np.concatenate(([True], time[1:] != time[:-1]))
    return Series(time=time[first], height=height[first])
