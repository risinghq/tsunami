"""Write a hazard assessment as JSON and as markdown tables."""

from collections.abc import Sequence
from typing import Any

import numpy as np

from tsunami import markdown
from tsunami.hazard.assess import Exceedance, Hazard, Peaks
from tsunami.hazard.zone import SIZES, Scenario
from tsunami.source.geo import Array


def as_dict(
    hazard: Hazard,
    peaks: Peaks,
    scenarios: Sequence[Scenario],
    ports: Sequence[str],
    thresholds: Array,
    years: int,
) -> dict[str, Any]:
    """Return the assessment as plain values, one entry per size and port."""
    sizes = []
    for k, size in enumerate(SIZES):
        mine = [i for i, s in enumerate(scenarios) if s.size == size]
        uniform = peaks.uniform[mine]
        stochastic = peaks.stochastic[mine].reshape(-1, len(ports))
        highest = uniform.argmax(axis=0)
        sizes.append(
            {
                "sections": size.sections,
                "mw": size.mw,
                "share": float(hazard.share[k]),
                "at_least_one": float(hazard.at_least_one[k]),
                "ports": {
                    port: {
                        "uniform_median": float(np.median(uniform[:, g])),
                        "uniform_max": float(uniform[highest[g], g]),
                        "uniform_max_time": float(peaks.time[mine][highest[g], g]),
                        "stochastic_median": float(np.median(stochastic[:, g])),
                        "stochastic_p95": float(np.percentile(stochastic[:, g], 95)),
                        "stochastic_max": float(stochastic[:, g].max()),
                    }
                    for g, port in enumerate(ports)
                },
            }
        )
    return {
        "years": years,
        "runs": hazard.runs,
        "ruptures": hazard.ruptures,
        "thresholds": thresholds.tolist(),
        "sizes": sizes,
        "exceedance": {
            "uniform": _exceedance(hazard.uniform, ports),
            "stochastic": _exceedance(hazard.stochastic, ports),
        },
    }


def tables(report: dict[str, Any]) -> str:
    """Return the occurrence, peak and exceedance tables in markdown.

    Heights are metres of sea surface at the gauge's cell, times minutes
    after the origin and probabilities per cent.
    """
    ports = list(report["sizes"][0]["ports"])
    years = report["years"]
    lines = [
        f"{report['runs']} catalogues of {years} years, {report['ruptures']} ruptures.",
        "",
        *markdown.table(
            ["Sections", "Mw", "Share of ruptures", f"At least one in {years} years"],
            [
                [
                    str(size["sections"]),
                    str(size["mw"]),
                    f"{100 * size['share']:.2f}",
                    f"{100 * size['at_least_one']:.2f}",
                ]
                for size in report["sizes"]
            ],
        ),
    ]
    peak_header = [
        "Mw",
        "Uniform median",
        "Uniform max",
        "Time",
        "KL median",
        "KL p95",
        "KL max",
    ]
    for port in ports:
        rows = []
        for size in report["sizes"]:
            p = size["ports"][port]
            rows.append(
                [
                    str(size["mw"]),
                    f"{p['uniform_median']:.2f}",
                    f"{p['uniform_max']:.2f}",
                    f"{p['uniform_max_time'] / 60:.0f}",
                    f"{p['stochastic_median']:.2f}",
                    f"{p['stochastic_p95']:.2f}",
                    f"{p['stochastic_max']:.2f}",
                ]
            )
        caption = (
            f"Peaks at {port}: uniform slip (median, highest and its time) "
            "and Karhunen-Loève slip (median, 95th percentile, highest)."
        )
        lines += ["", caption, "", *markdown.table(peak_header, rows)]
    thresholds = report["thresholds"]
    exceedance_header = [
        "Port",
        *(f"≥ {h:g} m" for h in thresholds),
        *(f"≥ {h:g} m in {years} y" for h in thresholds),
    ]
    for slip, label in (("uniform", "uniform slip"), ("stochastic", "KL slip")):
        exceedance = report["exceedance"][slip]
        rows = [
            [
                port,
                *(f"{100 * p:.1f}" for p in exceedance[port]["per_rupture"]),
                *(f"{100 * p:.1f}" for p in exceedance[port]["in_window"]),
            ]
            for port in ports
        ]
        caption = (
            f"Exceedance with {label}: per rupture (Davila eq. 11) and in "
            f"{years} years."
        )
        lines += [
            "",
            caption,
            "",
            *markdown.table(exceedance_header, rows, text_columns=1),
        ]
    return "\n".join(lines)


def _exceedance(exceedance: Exceedance, ports: Sequence[str]) -> dict[str, Any]:
    return {
        port: {
            "per_rupture": exceedance.per_rupture[:, g].tolist(),
            "in_window": exceedance.in_window[:, g].tolist(),
        }
        for g, port in enumerate(ports)
    }
