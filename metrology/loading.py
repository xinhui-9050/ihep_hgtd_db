from __future__ import annotations

from pathlib import Path

import pandas as pd

from .asic_metrics import calculate_asic_mf_edge_metrics
from .module_query import search_modules
from .specifications import load_loading_specs


def _to_float_or_none(value: float) -> float | None:
    if pd.isna(value):
        return None

    return float(value)


def _combine_pass_results(results: list[bool | None]) -> bool | None:
    if False in results:
        return False

    if None in results:
        return None

    return True


def _within_range(value: float, specification: dict[str, object]) -> bool:
    minimum = float(specification["minimum"])
    maximum = float(specification["maximum"])
    minimum_pass = (
        value >= minimum
        if specification["minimum_inclusive"]
        else value > minimum
    )
    maximum_pass = (
        value <= maximum
        if specification["maximum_inclusive"]
        else value < maximum
    )
    return minimum_pass and maximum_pass


def _within_absolute_limit(
    value: float,
    specification: dict[str, object],
) -> bool:
    maximum = float(specification["maximum_absolute"])

    if specification["inclusive"]:
        return abs(value) <= maximum

    return abs(value) < maximum


def classify_module_loading_status(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
    specs_path: str | Path | None = None,
) -> dict[str, dict[str, object]]:
    specifications = load_loading_specs(specs_path)["loading"]
    flex_overhang_spec = specifications["flex_overhang"]
    module_width_spec = specifications["module_width"]
    mean_spec = specifications["asic_mf_edge_mean"]
    rotation_spec = specifications["rotation_angle"]
    center_distance_spec = specifications["center_distance"]
    metrics = calculate_asic_mf_edge_metrics(df, module_ids=module_ids)
    modules = search_modules(df, module_ids=module_ids)
    results = {}

    for _, module in modules.iterrows():
        serial_number = str(module["SERIAL_NUMBER"])
        module_metrics = metrics[serial_number]

        flex_overhang = module["MODULE_FLEX_OVERHANGS_SENSOR"]
        flex_overhang_value = (
            None if pd.isna(flex_overhang) else bool(flex_overhang)
        )
        flex_overhang_pass = (
            None
            if flex_overhang_value is None
            else flex_overhang_value == flex_overhang_spec["required_value"]
        )

        module_width = _to_float_or_none(module["MODULE_WIDTH"])
        module_width_pass = (
            None
            if module_width is None
            else _within_range(module_width, module_width_spec)
        )

        hv_mean = module_metrics["HV"]["MEAN"]
        lv_mean = module_metrics["LV"]["MEAN"]
        hv_mean_pass = (
            None
            if hv_mean is None
            else _within_range(hv_mean, mean_spec)
        )
        lv_mean_pass = (
            None
            if lv_mean is None
            else _within_range(lv_mean, mean_spec)
        )

        hv_rotation = _to_float_or_none(module["ROTATION_ANGLE_ASIC_MF_HV"])
        lv_rotation = _to_float_or_none(module["ROTATION_ANGLE_ASIC_MF_LV"])
        hv_rotation_pass = (
            None
            if hv_rotation is None
            else _within_absolute_limit(hv_rotation, rotation_spec)
        )
        lv_rotation_pass = (
            None
            if lv_rotation is None
            else _within_absolute_limit(lv_rotation, rotation_spec)
        )

        center_distance = _to_float_or_none(
            module["DISTANCE_CENTER_MF_HYBRIDS"]
        )
        center_distance_pass = (
            None
            if center_distance is None
            else _within_absolute_limit(center_distance, center_distance_spec)
        )

        loading_pass = _combine_pass_results(
            [
                flex_overhang_pass,
                module_width_pass,
                hv_mean_pass,
                lv_mean_pass,
                hv_rotation_pass,
                lv_rotation_pass,
                center_distance_pass,
            ]
        )

        if loading_pass is True:
            status = "GOOD_FOR_LOADING"
        elif loading_pass is False:
            status = "NOT_GOOD_FOR_LOADING"
        else:
            status = "UNKNOWN"

        results[serial_number] = {
            "BATCH": str(module["BATCH"]),
            "STATUS": status,
            "PASS": loading_pass,
            "CHECKS": {
                "FLEX_OVERHANG": {
                    "VALUE": flex_overhang_value,
                    "PASS": flex_overhang_pass,
                },
                "MODULE_WIDTH": {
                    "VALUE": module_width,
                    "MIN": module_width_spec["minimum"],
                    "MAX": module_width_spec["maximum"],
                    "PASS": module_width_pass,
                },
                "HV_MEAN": {
                    "VALUE": hv_mean,
                    "MIN": mean_spec["minimum"],
                    "MAX": mean_spec["maximum"],
                    "PASS": hv_mean_pass,
                },
                "LV_MEAN": {
                    "VALUE": lv_mean,
                    "MIN": mean_spec["minimum"],
                    "MAX": mean_spec["maximum"],
                    "PASS": lv_mean_pass,
                },
                "HV_ROTATION": {
                    "VALUE": hv_rotation,
                    "MAX_ABS": rotation_spec["maximum_absolute"],
                    "PASS": hv_rotation_pass,
                },
                "LV_ROTATION": {
                    "VALUE": lv_rotation,
                    "MAX_ABS": rotation_spec["maximum_absolute"],
                    "PASS": lv_rotation_pass,
                },
                "CENTER_DISTANCE": {
                    "VALUE": center_distance,
                    "MAX_ABS": center_distance_spec["maximum_absolute"],
                    "PASS": center_distance_pass,
                },
            },
        }

    return results
