from __future__ import annotations

import pandas as pd

from .asic_metrics import calculate_asic_mf_edge_metrics
from .module_query import search_modules


ASIC_MF_EDGE_MEAN_MIN = 2.0
ASIC_MF_EDGE_MEAN_MAX = 2.4
MAX_ROTATION_ANGLE = 0.1
MAX_CENTER_DISTANCE = 0.1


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


def classify_module_loading_status(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
) -> dict[str, dict[str, object]]:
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
            None if flex_overhang_value is None else not flex_overhang_value
        )

        hv_mean = module_metrics["HV"]["MEAN"]
        lv_mean = module_metrics["LV"]["MEAN"]
        hv_mean_pass = (
            None
            if hv_mean is None
            else ASIC_MF_EDGE_MEAN_MIN <= hv_mean <= ASIC_MF_EDGE_MEAN_MAX
        )
        lv_mean_pass = (
            None
            if lv_mean is None
            else ASIC_MF_EDGE_MEAN_MIN <= lv_mean <= ASIC_MF_EDGE_MEAN_MAX
        )

        hv_rotation = _to_float_or_none(module["ROTATION_ANGLE_ASIC_MF_HV"])
        lv_rotation = _to_float_or_none(module["ROTATION_ANGLE_ASIC_MF_LV"])
        hv_rotation_pass = (
            None
            if hv_rotation is None
            else abs(hv_rotation) < MAX_ROTATION_ANGLE
        )
        lv_rotation_pass = (
            None
            if lv_rotation is None
            else abs(lv_rotation) < MAX_ROTATION_ANGLE
        )

        center_distance = _to_float_or_none(
            module["DISTANCE_CENTER_MF_HYBRIDS"]
        )
        center_distance_pass = (
            None
            if center_distance is None
            else abs(center_distance) < MAX_CENTER_DISTANCE
        )

        loading_pass = _combine_pass_results(
            [
                flex_overhang_pass,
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
                "HV_MEAN": {
                    "VALUE": hv_mean,
                    "MIN": ASIC_MF_EDGE_MEAN_MIN,
                    "MAX": ASIC_MF_EDGE_MEAN_MAX,
                    "PASS": hv_mean_pass,
                },
                "LV_MEAN": {
                    "VALUE": lv_mean,
                    "MIN": ASIC_MF_EDGE_MEAN_MIN,
                    "MAX": ASIC_MF_EDGE_MEAN_MAX,
                    "PASS": lv_mean_pass,
                },
                "HV_ROTATION": {
                    "VALUE": hv_rotation,
                    "MAX_ABS": MAX_ROTATION_ANGLE,
                    "PASS": hv_rotation_pass,
                },
                "LV_ROTATION": {
                    "VALUE": lv_rotation,
                    "MAX_ABS": MAX_ROTATION_ANGLE,
                    "PASS": lv_rotation_pass,
                },
                "CENTER_DISTANCE": {
                    "VALUE": center_distance,
                    "MAX_ABS": MAX_CENTER_DISTANCE,
                    "PASS": center_distance_pass,
                },
            },
        }

    return results
