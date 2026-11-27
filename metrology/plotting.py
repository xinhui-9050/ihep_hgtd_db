from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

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

    _plot_single_dimension_histogram(
        axes[0],
        result["MODULE_LENGTH"],
        length_specification,
        title="Module Length Distribution",
        xlabel="MODULE_LENGTH",
        bins=bins,
    )
    _plot_single_dimension_histogram(
        axes[1],
        result["MODULE_WIDTH"],
        width_specification,
        title="Module Width Distribution",
        xlabel="MODULE_WIDTH",
        bins=bins,
    )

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


def _plot_single_dimension_histogram(
    axis: Axes,
    values: pd.Series,
    specification: dict[str, object],
    *,
    title: str,
    xlabel: str,
    bins: int,
) -> None:
    axis.hist(values.dropna(), bins=bins)
    axis.set_title(title)
    axis.set_xlabel(xlabel)
    axis.set_ylabel("Count")
    _draw_range_specification(
        axis,
        values,
        specification,
        orientation="vertical",
    )
    axis.legend()
    axis.grid(True, alpha=0.3)


def plot_module_width_histogram(
    df: pd.DataFrame,
    bins: int = 20,
) -> Figure:
    result = search_modules(df)
    specifications = load_loading_specs()["loading"]

    if result.empty:
        raise ValueError("未找到模块")

    figure, axis = plt.subplots(figsize=(6, 5))
    _plot_single_dimension_histogram(
        axis,
        result["MODULE_WIDTH"],
        specifications["module_width"],
        title="Module Width Distribution",
        xlabel="MODULE_WIDTH",
        bins=bins,
    )
    figure.tight_layout()

    return figure


def plot_module_length_histogram(
    df: pd.DataFrame,
    bins: int = 20,
) -> Figure:
    result = search_modules(df)
    specifications = load_loading_specs()["loading"]

    if result.empty:
        raise ValueError("未找到模块")

    figure, axis = plt.subplots(figsize=(6, 5))
    _plot_single_dimension_histogram(
        axis,
        result["MODULE_LENGTH"],
        specifications["module_length"],
        title="Module Length Distribution",
        xlabel="MODULE_LENGTH",
        bins=bins,
    )
    figure.tight_layout()

    return figure


_STATUS_ORDER = ["GOOD_FOR_LOADING", "GOOD_AS_SPARE", "BAD", "UNKNOWN"]
_STATUS_LABELS = {
    "GOOD_FOR_LOADING": "Good for loading",
    "GOOD_AS_SPARE": "Good as spare",
    "BAD": "Bad",
    "UNKNOWN": "Unknown",
}
_STATUS_COLORS = {
    "GOOD_FOR_LOADING": "tab:green",
    "GOOD_AS_SPARE": "tab:orange",
    "BAD": "tab:red",
    "UNKNOWN": "tab:gray",
}


def _status_counts(
    loading_status: dict[str, dict[str, object]],
) -> dict[str, int]:
    counts = {status: 0 for status in _STATUS_ORDER}
    for result in loading_status.values():
        status = result["STATUS"]
        if status in counts:
            counts[status] += 1
    return counts


def plot_loading_status_pie(
    loading_status: dict[str, dict[str, object]],
) -> Figure:
    counts = _status_counts(loading_status)
    labels = [_STATUS_LABELS[status] for status in _STATUS_ORDER]
    values = [counts[status] for status in _STATUS_ORDER]
    colors = [_STATUS_COLORS[status] for status in _STATUS_ORDER]

    figure, axis = plt.subplots(figsize=(6, 5))
    axis.pie(
        values,
        labels=labels,
        colors=colors,
        autopct="%1.1f%%",
        startangle=90,
    )
    axis.set_title("Loading Status Distribution")
    figure.tight_layout()

    return figure


def plot_batch_status_stacked(
    loading_status: dict[str, dict[str, object]],
) -> Figure:
    batches = sorted(
        {
            result["BATCH"]
            for result in loading_status.values()
            if result["BATCH"] is not None
        },
        key=lambda value: str(value),
    )
    counts_by_batch = {
        batch: _status_counts(
            {
                sn: result
                for sn, result in loading_status.items()
                if result["BATCH"] == batch
            }
        )
        for batch in batches
    }

    figure, axis = plt.subplots(figsize=(6, 5))
    bottom = [0] * len(batches)
    for status in _STATUS_ORDER:
        values = [counts_by_batch[batch][status] for batch in batches]
        axis.bar(
            batches,
            values,
            bottom=bottom,
            label=_STATUS_LABELS[status],
            color=_STATUS_COLORS[status],
        )
        bottom = [current + value for current, value in zip(bottom, values)]
    axis.set_title("Loading Status by Batch")
    axis.set_xlabel("BATCH")
    axis.set_ylabel("Count")
    axis.legend()
    axis.grid(True, alpha=0.3, axis="y")
    figure.tight_layout()

    return figure


def plot_assembly_progress(progress: dict[str, object]) -> Figure:
    """Render daily and cumulative counts with equally spaced assembly dates."""
    rows = [row for row in progress["ROWS"] if row["ASSEMBLY_DATE"] is not None]
    figure, axis = plt.subplots(figsize=(12, 5))
    axis.set_title("Assembly Progress")
    if not rows:
        axis.text(0.5, 0.55, "No assembly dates recorded", ha="center", va="center",
                  transform=axis.transAxes)
        axis.text(0.5, 0.43, f"Date not recorded: {progress['UNDATED_COUNT']} modules",
                  ha="center", va="center", color="dimgray", transform=axis.transAxes)
        axis.set_axis_off()
        figure.tight_layout()
        return figure

    dates = [row["ASSEMBLY_DATE"] for row in rows]
    # Dates are chronological categories; elapsed time does not affect spacing.
    positions = list(range(len(rows)))
    bottom = [0] * len(rows)
    for status in _STATUS_ORDER:
        counts = [row[status] for row in rows]
        axis.bar(positions, counts, width=0.7, bottom=bottom,
                 label=_STATUS_LABELS[status], color=_STATUS_COLORS[status])
        bottom = [base + count for base, count in zip(bottom, counts)]
    axis.set_xlabel("Assembly date")
    axis.set_ylabel("Modules assembled per day")
    axis.set_ylim(bottom=0)
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    axis.set_xticks(positions, labels=dates)
    axis.tick_params(axis="x", labelrotation=35)
    for label in axis.get_xticklabels():
        label.set_ha("right")
    axis.grid(True, alpha=0.3, axis="y")

    cumulative = axis.twinx()
    cumulative.step(positions, [row["CUMULATIVE_COUNT"] for row in rows], where="post",
                    color="black", marker="o", linewidth=1.8, label="Cumulative (dated)")
    cumulative.set_ylabel("Cumulative assembled modules")
    cumulative.set_ylim(bottom=0)
    cumulative.yaxis.set_major_locator(MaxNLocator(integer=True))
    handles, labels = axis.get_legend_handles_labels()
    line_handles, line_labels = cumulative.get_legend_handles_labels()
    figure.legend(handles + line_handles, labels + line_labels, loc="lower center",
                  ncols=2, fontsize=8, frameon=False)
    figure.tight_layout(rect=(0, 0.14, 1, 1))
    return figure
