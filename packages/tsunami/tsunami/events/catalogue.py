"""Earthquakes whose tsunamis the toolkit checks against what gauges recorded.

Each event pins the USGS finite-fault file it was run with, since the USGS
revises its models and a newer version would change every number. Events from
before the USGS published finite faults have none. Origin and hypocentre are
the USGS catalogue's. Magnitude and mechanism are the USGS W-phase moment
tensor's, or for older events those of the study the entry cites.
"""

from dataclasses import dataclass

import numpy as np

from tsunami.observations import utc
from tsunami.source.scaling import RIGIDITY

USGS = "https://earthquake.usgs.gov/product/finite-fault"


@dataclass(frozen=True)
class Port:
    """A harbour the nonlinear run nests a 1 arc-second grid over.

    box is (west, east, south, north) in degrees and must lie inside the
    coast's box and the DEM tiles the run is given.
    """

    name: str
    box: tuple[float, float, float, float]


CALLAO = Port("Callao", (-77.22, -77.08, -12.12, -11.98))
CHIMBOTE = Port("Chimbote", (-78.66, -78.48, -9.22, -9.02))
PARACAS = Port("Paracas", (-76.36, -76.17, -13.92, -13.68))


@dataclass(frozen=True)
class Coast:
    """The stretch of coast the nonlinear run floods at 15 arc-seconds.

    box is (west, east, south, north) in degrees and holds the harbours and
    survey marks the run is scored on. Each port gets a finer nest when the
    run is given a DEM.
    """

    box: tuple[float, float, float, float]
    hours: float
    ports: tuple[Port, ...] = ()


@dataclass(frozen=True)
class Event:
    """An earthquake, the domain its tsunami is run on and its records.

    domain is (west, east, south, north) in degrees. records maps an NCEI
    gauge's location name to where its waveform comes from: "dart:ID" for an
    NDBC DART buoy or "ioc:CODE" for an IOC sea-level station. Every NCEI
    instrument reading inside the domain is a model gauge, with or without a
    waveform. rigidity in pascals turns the magnitude into the scaling
    rectangle's slip.
    """

    name: str
    title: str
    origin: np.datetime64
    mw: float
    lon: float
    lat: float
    depth: float
    strike: float
    dip: float
    rake: float
    finite_fault: str | None
    ncei: int
    domain: tuple[float, float, float, float]
    hours: float
    records: dict[str, str]
    rigidity: float = RIGIDITY
    coast: Coast | None = None


EVENTS = {
    event.name: event
    for event in (
        Event(
            name="pisco2007",
            title="Pisco, Peru, 2007 (Mw 8.0)",
            origin=utc("2007-08-15T23:40:57"),
            mw=8.0,
            lon=-76.603,
            lat=-13.386,
            depth=39e3,
            strike=324.0,
            dip=14.0,
            rake=63.0,
            finite_fault=f"{USGS}/usp000fjta/us/1539808112629/complete_inversion.fsp",
            ncei=3168,
            domain=(-88.0, -69.0, -24.0, -8.0),
            hours=4.0,
            records={"D32401 BPR, W-SW OF ARICA, CHILE": "dart:32401"},
            coast=Coast(
                box=(-78.5, -75.0, -15.6, -11.7), hours=3.0, ports=(CALLAO, PARACAS)
            ),
        ),
        # Jimenez et al. (2023), JDR 18(8) 825: Mw 8.1 and the 330/17/90
        # plane of their joint inversion. The USGS lists Ms 7.6.
        Event(
            name="lima1974",
            title="Lima, Peru, 1974 (Mw 8.1)",
            origin=utc("1974-10-03T14:21:29"),
            mw=8.1,
            lon=-77.795,
            lat=-12.265,
            depth=13e3,
            strike=330.0,
            dip=17.0,
            rake=90.0,
            finite_fault=None,
            ncei=2068,
            domain=(-84.0, -74.0, -18.0, -8.0),
            hours=3.0,
            records={},
            coast=Coast(box=(-79.0, -76.0, -13.8, -10.8), hours=2.0, ports=(CALLAO,)),
        ),
        # Jimenez, Calvo and Tavera (2015), RIF 18: the GCMT plane, and the
        # 20 GPa rigidity of a slow tsunami earthquake on the shallow
        # interface.
        Event(
            name="chimbote1996",
            title="Chimbote, Peru, 1996 (Mw 7.5)",
            origin=utc("1996-02-21T12:51:01"),
            mw=7.5,
            lon=-79.587,
            lat=-9.593,
            depth=10e3,
            strike=335.0,
            dip=14.0,
            rake=88.0,
            finite_fault=None,
            ncei=2261,
            domain=(-86.0, -76.0, -14.0, -5.0),
            hours=3.0,
            records={},
            rigidity=2e10,
            coast=Coast(box=(-80.5, -77.8, -10.8, -7.8), hours=2.5, ports=(CHIMBOTE,)),
        ),
        Event(
            name="maule2010",
            title="Maule, Chile, 2010 (Mw 8.8)",
            origin=utc("2010-02-27T06:34:11"),
            mw=8.8,
            lon=-72.898,
            lat=-36.122,
            depth=22.9e3,
            strike=17.0,
            dip=13.0,
            rake=108.0,
            finite_fault=f"{USGS}/usp000h7rf/us/1539808357633/complete_inversion.fsp",
            ncei=4682,
            domain=(-90.0, -69.0, -42.0, -10.0),
            hours=5.0,
            records={
                "D32412 BPR, SW OF LIMA, PERU": "dart:32412",
                "TALCAHUANO": "ioc:talc",
                "VALPARAISO": "ioc:valp",
                "COQUIMBO": "ioc:coqu",
                "CALLAO LA PUNTA": "ioc:call",
            },
            coast=Coast(box=(-75.0, -71.5, -38.8, -32.5), hours=4.0),
        ),
        Event(
            name="iquique2014",
            title="Iquique, Chile, 2014 (Mw 8.2)",
            origin=utc("2014-04-01T23:46:47"),
            mw=8.2,
            lon=-70.7691,
            lat=-19.6097,
            depth=25e3,
            strike=358.0,
            dip=11.0,
            rake=107.0,
            finite_fault=f"{USGS}/usc000nzvd/us/1539808722675/complete_inversion.fsp",
            ncei=5557,
            domain=(-80.0, -69.0, -28.0, -11.0),
            hours=3.0,
            records={
                "D32401 BPR, W-SW OF ARICA, CHILE": "dart:32401",
                "D32402 BPR, W OF CALDERA, CHILE": "dart:32402",
                "PISAGUA": "ioc:pisa",
                "IQUIQUE": "ioc:iqui",
                "ARICA": "ioc:aric",
                "MATARANI": "ioc:mata",
                "CALLAO LA PUNTA": "ioc:call",
            },
            coast=Coast(box=(-72.0, -69.9, -21.5, -18.2), hours=3.0),
        ),
        Event(
            name="illapel2015",
            title="Illapel, Chile, 2015 (Mw 8.3)",
            origin=utc("2015-09-16T22:54:32"),
            mw=8.3,
            lon=-71.6744,
            lat=-31.5729,
            depth=22.44e3,
            strike=353.0,
            dip=19.0,
            rake=83.0,
            finite_fault=f"{USGS}/us20003k7a/us/1539809967421/complete_inversion.fsp",
            ncei=5590,
            domain=(-80.0, -69.0, -38.0, -24.0),
            hours=3.0,
            records={
                "D32402 BPR, W OF CALDERA, CHILE": "dart:32402",
                "COQUIMBO": "ioc:coqu",
                "VALPARAISO": "ioc:valp",
                "TALCAHUANO": "ioc:talc",
            },
        ),
    )
}
