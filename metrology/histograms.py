"""Grouped histograms of stored metrology measurements; no new acceptance rules."""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
import pandas as pd

from .specifications import load_loading_specs


# Field, display name, stored unit, authoritative specification key.
HISTOGRAM_GROUPS = {
    "Dimensions": (
        ("MODULE_LENGTH", "Module length", "mm", "module_length"),
        ("MODULE_WIDTH", "Module width", "mm", "module_width"),
    ),
    "Glue amount": (("GLUE_WEIGHT", "Glue amount (weight)", "mg", "glue_weight"),),
    "Module gaps": (
        ("ASIC_GAP", "ASIC gap", "um", "asic_gap"),
        ("GAP_SENSORS_CONNECTOR_SIDE", "Sensor gap - connector side", "um", "average_sensor_gap"),
        ("GAP_SENSORS_WB_SIDE", "Sensor gap - wire bonds side", "um", "average_sensor_gap"),
    ),
    "Loading glue heights": tuple(
        (f"THICKNESS_{position}", f"Loading glue position - {position}", "mm", "module_thickness")
        for position in ("HV_C", "HV_WB", "LV_C", "LV_WB")
    ),
    "Alignment": (
        ("ASIC_MF_EDGE_OUTER_HV", "ASIC MF edge - HV outer", "mm", "asic_mf_edge_mean"),
        ("ASIC_MF_EDGE_CENTER_HV", "ASIC MF edge - HV center", "mm", "asic_mf_edge_mean"),
        ("ASIC_MF_EDGE_OUTER_LV", "ASIC MF edge - LV outer", "mm", "asic_mf_edge_mean"),
        ("ASIC_MF_EDGE_CENTER_LV", "ASIC MF edge - LV center", "mm", "asic_mf_edge_mean"),
        ("ROTATION_ANGLE_ASIC_MF_HV", "ASIC MF rotation - HV", "degree", "rotation_angle"),
        ("ROTATION_ANGLE_ASIC_MF_LV", "ASIC MF rotation - LV", "degree", "rotation_angle"),
        ("ROTATION_ANGLE_SENSORS", "Sensor rotation", "degree", "sensor_rotation"),
        ("DISTANCE_CENTER_MF_HYBRIDS", "Flex-to-hybrid center distance", "mm", "center_distance"),
    ),
}


def _draw_specification(axis, values, specification):
    if "maximum_absolute" in specification:
        bounds = [("min", -specification["maximum_absolute"]), ("max", specification["maximum_absolute"])]
    else:
        bounds = [(label, specification[key]) for label, key in (("min", "minimum"), ("max", "maximum"))
                  if key in specification]
    if not bounds:
        return
    enabled = specification.get("enabled", True)
    for label, value in bounds:
        axis.axvline(value, color="tab:red" if enabled else "gray", linestyle="--", linewidth=1.5,
                     label=f"{'Spec' if enabled else 'Disabled spec'} {label}: {value:g}")
    limits = [float(value) for _, value in bounds]
    if not values.empty:
        limits.extend([values.min(), values.max()])
    low, high = min(limits), max(limits)
    padding = (high - low) * .05 if high > low else max(abs(low) * .05, .01)
    axis.set_xlim(low - padding, high + padding)
    axis.legend(fontsize=8)


def plot_metrology_histograms(df: pd.DataFrame, group: str = "Dimensions", bins: int = 20,
                              *, specs_path: str | Path | None = None) -> Figure:
    """Plot a preselected module subset, keeping missing values and outliers explicit.

    Use DB units as stored (gap values are already converted to um by the TXT importer).
    Disabled criteria remain visible as gray reference lines; hidden criteria stay hidden.
    """
    if group not in HISTOGRAM_GROUPS:
        raise ValueError(f"Unknown histogram group: {group}")
    if isinstance(bins, bool) or not isinstance(bins, int) or bins <= 0:
        raise ValueError("Histogram bins must be a positive integer")
    specs = load_loading_specs(specs_path)["loading"]
    fields = [item for item in HISTOGRAM_GROUPS[group] if specs[item[3]].get("visible", True)]
    columns = min(2, len(fields)) or 1
    rows = max(1, (len(fields) + columns - 1) // columns)
    figure, axes = plt.subplots(rows, columns, figsize=(7 * columns, 4.5 * rows), squeeze=False)
    if not fields:
        axes[0, 0].text(.5, .5, "No visible measurements in this group", ha="center", va="center")
        axes[0, 0].set_axis_off()
    for axis, (field, title, unit, spec_name) in zip(axes.flat, fields):
        raw = df[field] if field in df else pd.Series(index=df.index, dtype="float64")
        values = (pd.to_numeric(raw, errors="coerce")
                  .replace([float("inf"), float("-inf")], float("nan")).dropna().astype(float))
        _draw_specification(axis, values, specs[spec_name])
        if values.empty:
            axis.text(.5, .5, "No measurements / UNKNOWN", transform=axis.transAxes, ha="center", va="center")
        else:
            axis.hist(values, bins=bins, range=axis.get_xlim() if axis.lines else None,
                      color="tab:blue", alpha=.8)
        axis.set_title(f"{title}\nN={len(values)} · Missing/invalid={len(df) - len(values)}")
        axis.set_xlabel(f"{field} ({unit})")
        axis.set_ylabel("Count")
        axis.yaxis.set_major_locator(MaxNLocator(integer=True))
        axis.grid(True, axis="y", alpha=.3)
    for axis in list(axes.flat)[max(1, len(fields)):]:
        figure.delaxes(axis)
    figure.tight_layout()
    return figure
