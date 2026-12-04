import logging
from html import escape
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

# The green.dat gauge columns, in order, with each station's fourth-root
# report factor.
STATION_FACTORS: tuple[tuple[str, float], ...] = (
    ("La Cruz", (12.9 / 14.0) ** 0.25),
    ("Talara", (183.1 / 20.0) ** 0.25),
    ("Paita", (50.0 / 210.0) ** 0.25),
    ("Pimentel", (26.2 / 54.0) ** 0.25),
    ("Salaverry", (247.1 / 24.0) ** 0.25),
    ("Chimbote", (51.7 / 28.0) ** 0.25),
    ("Huarmey", (69.7 / 14.0) ** 0.25),
    ("Huacho", (148.9 / 12.0) ** 0.25),
    ("Callao", (76.0 / 16.0) ** 0.25),
    ("Cerro Azul", (125.4 / 12.0) ** 0.25),
    ("Pisco", (25.0 / 36.0) ** 0.25),
    ("San Juan", (222.2 / 8.0) ** 0.25),
    ("Atico", (163.5 / 84.0) ** 0.25),
    ("Camana", (46.1 / 350.0) ** 0.25),
    ("Matarani", (313.4 / 112.0) ** 0.25),
    ("Ilo", (455.9 / 26.0) ** 0.25),
    ("Arica", (48.0 / 10.0) ** 0.25),
)

# The stations the mareogram shows.
MAREOGRAM_STATIONS = ("Talara", "Callao", "Matarani")

# (largest station peak in m, panel half-range in m, tick spacing) for the
# mareogram, first match wins.
MAREOGRAM_SCALES: tuple[tuple[float, float, str], ...] = (
    (0.1, 0.1, "small"),
    (0.2, 0.2, "small"),
    (0.6, 0.6, "medium"),
    (1.0, 1.0, "medium"),
    (2.0, 2.0, "medium"),
    (3.0, 3.0, "large"),
    (4.0, 4.0, "large"),
    (float("inf"), 5.0, "large"),
)


def process_tsunami_data(working_dir: Path) -> None:
    """Plot the report stations of zfolder/green.dat as mareograma.svg."""
    green_path = working_dir / "zfolder" / "green.dat"
    try:
        data = np.loadtxt(green_path, ndmin=2)
    except OSError as e:
        raise FileNotFoundError(f"Failed to read green.dat: {e}") from e

    hours = data[:, 0] / 60.0
    factors = np.array([factor for _name, factor in STATION_FACTORS])
    heights = data[:, 1 : len(STATION_FACTORS) + 1] * factors
    column = {name: i for i, (name, _factor) in enumerate(STATION_FACTORS)}

    largest = float(heights.max())
    scale, tick_type = next(
        (scale, tick_type)
        for limit, scale, tick_type in MAREOGRAM_SCALES
        if largest <= limit
    )
    series = [(name, heights[:, column[name]]) for name in MAREOGRAM_STATIONS]
    plot_mareograma(hours, series, working_dir / "mareograma.svg", scale, tick_type)


def plot_mareograma(
    times: np.ndarray,
    stations: list[tuple[str, np.ndarray]],
    output: Path,
    scale: float,
    tick_type: str,
) -> None:
    """Write one panel per station series, time in hours, height in m."""
    width = 720
    height = 560
    margin_left = 72
    margin_right = 28
    margin_top = 28
    panel_height = 120
    panel_gap = 45
    plot_width = width - margin_left - margin_right
    duration_hours = 28.0

    y_step = {"small": 0.05, "medium": 0.2, "large": 1.0}[tick_type]
    y_ticks = _tick_values(-scale, scale, y_step)
    x_ticks = list(range(0, int(duration_hours) + 1, 2))

    def x_to_px(value: float) -> float:
        return margin_left + (value / duration_hours) * plot_width

    def y_to_px(value: float, top: float) -> float:
        return top + ((scale - value) / (2 * scale)) * panel_height

    style = (
        "<style>text{font-family:Helvetica,Arial,sans-serif;font-size:12px}"
        ".axis{stroke:#111;stroke-width:1}.grid{stroke:#ddd;stroke-width:1}"
        ".series{fill:none;stroke:#1d4ed8;stroke-width:1.5}</style>"
    )
    elements = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        ),
        '<rect width="100%" height="100%" fill="white"/>',
        style,
    ]

    for panel_index, (station, values) in enumerate(stations):
        top = margin_top + panel_index * (panel_height + panel_gap)
        bottom = top + panel_height

        elements.extend(
            [
                f'<rect x="{margin_left}" y="{top}" width="{plot_width}" '
                f'height="{panel_height}" fill="none" class="axis"/>',
                f'<text x="{margin_left + 8}" y="{top + 18}">{escape(station)}</text>',
            ]
        )

        for x_tick in x_ticks:
            x = x_to_px(x_tick)
            elements.append(
                f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" '
                f'y2="{bottom}" class="grid"/>'
            )
            if panel_index == len(stations) - 1:
                elements.append(
                    f'<text x="{x:.2f}" y="{bottom + 18}" '
                    f'text-anchor="middle">{x_tick}</text>'
                )

        for y_tick in y_ticks:
            y_pos = y_to_px(y_tick, top)
            elements.append(
                f'<line x1="{margin_left}" y1="{y_pos:.2f}" '
                f'x2="{margin_left + plot_width}" y2="{y_pos:.2f}" class="grid"/>'
            )
            elements.append(
                f'<text x="{margin_left - 8}" y="{y_pos + 4:.2f}" '
                f'text-anchor="end">{y_tick:g}</text>'
            )

        points = " ".join(
            f"{x_to_px(float(t)):.2f},{y_to_px(float(v), top):.2f}"
            for t, v in zip(times, values, strict=True)
        )
        elements.append(f'<polyline points="{points}" class="series"/>')

        if panel_index == 1:
            elements.append(
                f'<text x="20" y="{top + panel_height / 2:.2f}" '
                'transform="rotate(-90 20 '
                f'{top + panel_height / 2:.2f})" text-anchor="middle">H (m)</text>'
            )

    elements.append(
        f'<text x="{margin_left + plot_width / 2:.2f}" y="{height - 12}" '
        'text-anchor="middle">Time (h)</text>'
    )
    elements.append("</svg>")

    output.write_text("\n".join(elements), encoding="utf-8")


def _tick_values(start: float, stop: float, step: float) -> list[float]:
    count = round((stop - start) / step)
    return [round(start + i * step, 10) for i in range(count + 1)]
