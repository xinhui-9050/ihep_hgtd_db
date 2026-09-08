from __future__ import annotations

import pandas as pd

from .module_query import search_modules


def _to_float_or_none(value: float) -> float | None:
    if pd.isna(value):
        return None

    return float(value)


def _calculate_asic_mf_edge_pair(
    outer: float,
    center: float,
) -> dict[str, float | None]:
    outer_value = _to_float_or_none(outer)
    center_value = _to_float_or_none(center)

    if outer_value is None or center_value is None:
        mean = None
        difference = None
    else:
        mean = (outer_value + center_value) / 2
        difference = outer_value - center_value

    return {
        "OUTER": outer_value,
        "CENTER": center_value,
        "MEAN": mean,
        "DIFFERENCE": difference,
    }


def calculate_asic_mf_edge_metrics(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
) -> dict[str, dict[str, object]]:
    result = search_modules(df, module_ids=module_ids)

    if result.empty:
        raise ValueError("Module not found")

    if module_ids is not None:
        found_modules = set(result["SERIAL_NUMBER"])
        missing_modules = [
            module_id
            for module_id in module_ids
            if module_id not in found_modules
        ]

        if missing_modules:
            raise ValueError(f"Cannot find modules: {missing_modules}")

    metrics = {}

    for _, module in result.iterrows():
        serial_number = str(module["SERIAL_NUMBER"])

        if serial_number in metrics:
            raise ValueError(f"Module SN is not unique: {serial_number}")

        metrics[serial_number] = {
            "BATCH": None if pd.isna(module["BATCH"]) else str(module["BATCH"]),
            "HV": _calculate_asic_mf_edge_pair(
                module["ASIC_MF_EDGE_OUTER_HV"],
                module["ASIC_MF_EDGE_CENTER_HV"],
            ),
            "LV": _calculate_asic_mf_edge_pair(
                module["ASIC_MF_EDGE_OUTER_LV"],
                module["ASIC_MF_EDGE_CENTER_LV"],
            ),
        }

    return metrics


def _check_asic_mf_edge_pair(
    metrics: dict[str, object],
    mean_min: float,
    mean_max: float,
    max_abs_difference: float,
) -> dict[str, object]:
    mean = metrics["MEAN"]
    difference = metrics["DIFFERENCE"]

    if mean is None or difference is None:
        mean_pass = None
        difference_pass = None
        pair_pass = None
    else:
        mean_pass = mean_min <= mean <= mean_max
        difference_pass = abs(difference) <= max_abs_difference
        pair_pass = mean_pass and difference_pass

    return {
        **metrics,
        "MEAN_PASS": mean_pass,
        "DIFFERENCE_PASS": difference_pass,
        "PASS": pair_pass,
    }


def _combine_pass_results(results: list[bool | None]) -> bool | None:
    if False in results:
        return False

    if None in results:
        return None

    return True


def check_asic_mf_edge_spec(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
    *,
    hv_mean_min: float,
    hv_mean_max: float,
    lv_mean_min: float,
    lv_mean_max: float,
    hv_max_abs_difference: float,
    lv_max_abs_difference: float,
) -> dict[str, dict[str, object]]:
    if hv_mean_min > hv_mean_max:
        raise ValueError("HV平均值下限不能大于上限")

    if lv_mean_min > lv_mean_max:
        raise ValueError("LV平均值下限不能大于上限")

    if hv_max_abs_difference < 0 or lv_max_abs_difference < 0:
        raise ValueError("最大允许绝对差值不能为负数")

    metrics = calculate_asic_mf_edge_metrics(df, module_ids=module_ids)
    results = {}

    for serial_number, module_metrics in metrics.items():
        hv = _check_asic_mf_edge_pair(
            module_metrics["HV"],
            hv_mean_min,
            hv_mean_max,
            hv_max_abs_difference,
        )
        lv = _check_asic_mf_edge_pair(
            module_metrics["LV"],
            lv_mean_min,
            lv_mean_max,
            lv_max_abs_difference,
        )

        results[serial_number] = {
            "BATCH": module_metrics["BATCH"],
            "HV": hv,
            "LV": lv,
            "PASS": _combine_pass_results([hv["PASS"], lv["PASS"]]),
        }

    return results
