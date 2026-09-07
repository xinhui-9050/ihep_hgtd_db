from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from .asic_metrics import calculate_asic_mf_edge_metrics
from .module_query import search_modules
from .specifications import load_loading_specs


SPECIFICATION_COLOR = "tab:red"
SPECIFICATION_LINESTYLE = "--"
SPECIFICATION_PADDING_FRACTION = 0.05


def _draw_range_specification(
    axis: Axes,
    values: pd.Series | list[float | None],
    specification: dict[str, object],
    *,
    orientation: str,
    label_prefix: str = "Spec",
) -> None:
    minimum = float(specification["minimum"])
    maximum = float(specification["maximum"])
    padding = (maximum - minimum) * SPECIFICATION_PADDING_FRACTION
    numeric_values = pd.to_numeric(
        pd.Series(values, dtype="float64"),
        errors="coerce",
    ).dropna()
    data_minimum = (
        float(numeric_values.min())
        if not numeric_values.empty
        else minimum
    )
    data_maximum = (
        float(numeric_values.max())
        if not numeric_values.empty
        else maximum
    )
    display_minimum = min(minimum, data_minimum) - padding
    display_maximum = max(maximum, data_maximum) + padding

    if orientation == "horizontal":
        axis.axhline(
            minimum,
            color=SPECIFICATION_COLOR,
            linestyle=SPECIFICATION_LINESTYLE,
            linewidth=1.5,
            label=f"{label_prefix} min: {minimum:g}",
        )
        axis.axhline(
            maximum,
            color=SPECIFICATION_COLOR,
            linestyle=SPECIFICATION_LINESTYLE,
            linewidth=1.5,
            label=f"{label_prefix} max: {maximum:g}",
        )
        axis.set_ylim(display_minimum, display_maximum)
    elif orientation == "vertical":
        axis.axvline(
            minimum,
            color=SPECIFICATION_COLOR,
            linestyle=SPECIFICATION_LINESTYLE,
            linewidth=1.5,
            label=f"{label_prefix} min: {minimum:g}",
        )
        axis.axvline(
            maximum,
            color=SPECIFICATION_COLOR,
            linestyle=SPECIFICATION_LINESTYLE,
            linewidth=1.5,
            label=f"{label_prefix} max: {maximum:g}",
        )
        axis.set_xlim(display_minimum, display_maximum)
    else:
        raise ValueError(f"Unsupported specification orientation: {orientation}")


def plot_module_dimensions(
    df: pd.DataFrame,
    batch: str | None = None,
) -> Figure:
    result = search_modules(df, batch=batch)
    specifications = load_loading_specs()["loading"]
    width_specification = specifications["module_width"]
    length_specification = specifications["module_length"]

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    positions = range(len(result))
    tick_step = max(1, len(result) // 10)
    tick_positions = list(positions)[::tick_step]
    tick_labels = result["SERIAL_NUMBER"].iloc[::tick_step]

    figure, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    axes[0].scatter(positions, result["MODULE_LENGTH"])
    axes[0].set_title("Module Length")
    axes[0].set_ylabel("MODULE_LENGTH")
    _draw_range_specification(
        axes[0],
        result["MODULE_LENGTH"],
        length_specification,
        orientation="horizontal",
    )
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)

    axes[1].scatter(positions, result["MODULE_WIDTH"])
    axes[1].set_title("Module Width")
    axes[1].set_xlabel("SERIAL_NUMBER")
    axes[1].set_ylabel("MODULE_WIDTH")
    axes[1].set_xticks(tick_positions, tick_labels, rotation=45, ha="right")
    _draw_range_specification(
        axes[1],
        result["MODULE_WIDTH"],
        width_specification,
        orientation="horizontal",
    )
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    figure.tight_layout()

    return figure


def plot_dimension_histograms(
    df: pd.DataFrame,
    batch: str | None = None,
    bins: int = 20,
) -> Figure:
    result = search_modules(df, batch=batch)
    specifications = load_loading_specs()["loading"]
    width_specification = specifications["module_width"]
    length_specification = specifications["module_length"]

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    figure, axes = plt.subplots(1, 2, figsize=(12, 5))

    axes[0].hist(result["MODULE_LENGTH"].dropna(), bins=bins)
    axes[0].set_title("Module Length Distribution")
    axes[0].set_xlabel("MODULE_LENGTH")
    axes[0].set_ylabel("Count")
    _draw_range_specification(
        axes[0],
        result["MODULE_LENGTH"],
        length_specification,
        orientation="vertical",
    )
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)

    axes[1].hist(result["MODULE_WIDTH"].dropna(), bins=bins)
    axes[1].set_title("Module Width Distribution")
    axes[1].set_xlabel("MODULE_WIDTH")
    axes[1].set_ylabel("Count")
    _draw_range_specification(
        axes[1],
        result["MODULE_WIDTH"],
        width_specification,
        orientation="vertical",
    )
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    figure.tight_layout()

    return figure


def plot_asic_mf_edge_metrics(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
) -> Figure:
    mean_specification = load_loading_specs()["loading"][
        "asic_mf_edge_mean"
    ]
    metrics = calculate_asic_mf_edge_metrics(
        df,
        module_ids=module_ids,
    )

    serial_numbers = list(metrics)
    positions = range(len(serial_numbers))
    tick_step = max(1, len(serial_numbers) // 10)
    tick_positions = list(positions)[::tick_step]
    tick_labels = serial_numbers[::tick_step]

    hv_outer = [metrics[sn]["HV"]["OUTER"] for sn in serial_numbers]
    hv_center = [metrics[sn]["HV"]["CENTER"] for sn in serial_numbers]
    hv_mean = [metrics[sn]["HV"]["MEAN"] for sn in serial_numbers]
    hv_difference = [
        metrics[sn]["HV"]["DIFFERENCE"]
        for sn in serial_numbers
    ]

    lv_outer = [metrics[sn]["LV"]["OUTER"] for sn in serial_numbers]
    lv_center = [metrics[sn]["LV"]["CENTER"] for sn in serial_numbers]
    lv_mean = [metrics[sn]["LV"]["MEAN"] for sn in serial_numbers]
    lv_difference = [
        metrics[sn]["LV"]["DIFFERENCE"]
        for sn in serial_numbers
    ]

    figure, axes = plt.subplots(
        2,
        2,
        figsize=(14, 9),
        sharex=True,
    )

    axes[0, 0].scatter(positions, hv_outer, label="OUTER")
    axes[0, 0].scatter(positions, hv_center, label="CENTER")
    axes[0, 0].scatter(positions, hv_mean, label="MEAN")
    axes[0, 0].set_title("ASIC MF Edge HV")
    axes[0, 0].set_ylabel("HV")
    _draw_range_specification(
        axes[0, 0],
        hv_outer + hv_center + hv_mean,
        mean_specification,
        orientation="horizontal",
        label_prefix="Mean spec",
    )
    axes[0, 0].legend()
    axes[0, 0].grid(True, alpha=0.3)

    axes[0, 1].scatter(positions, lv_outer, label="OUTER")
    axes[0, 1].scatter(positions, lv_center, label="CENTER")
    axes[0, 1].scatter(positions, lv_mean, label="MEAN")
    axes[0, 1].set_title("ASIC MF Edge LV")
    axes[0, 1].set_ylabel("LV")
    _draw_range_specification(
        axes[0, 1],
        lv_outer + lv_center + lv_mean,
        mean_specification,
        orientation="horizontal",
        label_prefix="Mean spec",
    )
    axes[0, 1].legend()
    axes[0, 1].grid(True, alpha=0.3)

    axes[1, 0].scatter(positions, hv_difference)
    axes[1, 0].axhline(0, color="black", linewidth=1)
    axes[1, 0].set_title("ASIC MF Edge HV Difference")
    axes[1, 0].set_xlabel("SERIAL_NUMBER")
    axes[1, 0].set_ylabel("OUTER - CENTER")
    axes[1, 0].set_xticks(
        tick_positions,
        tick_labels,
        rotation=45,
        ha="right",
    )
    axes[1, 0].grid(True, alpha=0.3)

    axes[1, 1].scatter(positions, lv_difference)
    axes[1, 1].axhline(0, color="black", linewidth=1)
    axes[1, 1].set_title("ASIC MF Edge LV Difference")
    axes[1, 1].set_xlabel("SERIAL_NUMBER")
    axes[1, 1].set_ylabel("OUTER - CENTER")
    axes[1, 1].set_xticks(
        tick_positions,
        tick_labels,
        rotation=45,
        ha="right",
    )
    axes[1, 1].grid(True, alpha=0.3)

    figure.tight_layout()

    return figure
