import json
from datetime import UTC, datetime
from pathlib import Path

from api.usgs import parse_events, preferred_mechanism
from tsdhn.domain import Mechanism

DATA = Path(__file__).parent / "data"


def test_events_are_read_with_their_oceanic_flag() -> None:
    events = parse_events(json.loads((DATA / "usgs_feed.json").read_bytes()))

    assert [(e.id, e.oceanic) for e in events] == [
        ("us6000uee5", True),
        ("us6000u43g", False),
        ("us6000u18k", False),
    ]
    attu = events[0]
    assert (attu.lon, attu.lat, attu.depth) == (177.1494, 51.7693, 10.0)
    assert (attu.magnitude, attu.magnitude_type) == (7.4, "mww")
    assert attu.place == "295 km ESE of Attu Station, Alaska"
    assert attu.origin.tzinfo is UTC
    assert attu.origin > datetime(2026, 1, 1, tzinfo=UTC)


def test_the_mechanism_is_the_shallower_plane_of_the_preferred_tensor() -> None:
    detail = json.loads((DATA / "usgs_detail.json").read_bytes())

    assert preferred_mechanism(detail) == Mechanism(
        strike=233.13, dip=67.93, rake=-17.12
    )


def test_an_event_without_a_tensor_has_no_mechanism() -> None:
    detail = json.loads((DATA / "usgs_detail.json").read_bytes())
    del detail["properties"]["products"]["moment-tensor"]

    assert preferred_mechanism(detail) is None


def test_a_tensor_without_planes_has_no_mechanism() -> None:
    detail = json.loads((DATA / "usgs_detail.json").read_bytes())
    for tensor in detail["properties"]["products"]["moment-tensor"]:
        tensor["properties"] = {}

    assert preferred_mechanism(detail) is None
