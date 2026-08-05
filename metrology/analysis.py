import pandas as pd

from .query import search_modules


ASIC_MF_EDGE_MEAN_MIN = 2.0
ASIC_MF_EDGE_MEAN_MAX = 2.4
MAX_ROTATION_ANGLE = 0.1
MAX_CENTER_DISTANCE = 0.1


def _to_float_or_none(value: float) -> float | None:
    if pd.isna(value):
        return None

    return float(value)


def _calculate_statistics(series: pd.Series) -> dict[str, int | float | None]:
    return {
        "VALID_COUNT": int(series.count()),
        "MISSING_COUNT": int(series.isna().sum()),
        "MEAN": _to_float_or_none(series.mean()),
        "STD": _to_float_or_none(series.std()),
        "MIN": _to_float_or_none(series.min()),
        "Q1": _to_float_or_none(series.quantile(0.25)),
        "MEDIAN": _to_float_or_none(series.median()),
        "Q3": _to_float_or_none(series.quantile(0.75)),
        "MAX": _to_float_or_none(series.max()),
    }


def calculate_dimension_statistics(df: pd.DataFrame,
                                   batch: str | None = None,
                                  ) -> dict[str, object]:
    result = search_modules(df, batch=batch)

    if result.empty:
        raise ValueError(f"未找到批次: {batch}")

    return {
        "BATCH": batch,
        "MODULE_COUNT": len(result),
        "MODULE_LENGTH": _calculate_statistics(result["MODULE_LENGTH"]),
        "MODULE_WIDTH": _calculate_statistics(result["MODULE_WIDTH"]),
        "ASIC_MF_EDGE_OUTER_HV": _calculate_statistics(result["ASIC_MF_EDGE_OUTER_HV"]),
        "ASIC_MF_EDGE_CENTER_HV": _calculate_statistics(result["ASIC_MF_EDGE_CENTER_HV"]),
        "ASIC_MF_EDGE_OUTER_LV": _calculate_statistics(result["ASIC_MF_EDGE_OUTER_LV"]),
        "ASIC_MF_EDGE_CENTER_LV": _calculate_statistics(result["ASIC_MF_EDGE_CENTER_LV"]),
    }


def _calculate_asic_mf_edge_pair(outer: float,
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


def calculate_asic_mf_edge_metrics(df: pd.DataFrame,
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
            "BATCH": str(module["BATCH"]),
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


def _check_asic_mf_edge_pair(metrics: dict[str, object],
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


def _combine_pass_results(
    results: list[bool | None],
) -> bool | None:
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

    metrics = calculate_asic_mf_edge_metrics(
        df,
        module_ids=module_ids,
    )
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
            "PASS": _combine_pass_results(
                [
                    hv["PASS"],
                    lv["PASS"],
                ]
            ),
        }

    return results


def classify_module_loading_status(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
) -> dict[str, dict[str, object]]:
    metrics = calculate_asic_mf_edge_metrics(
        df,
        module_ids=module_ids,
    )
    modules = search_modules(
        df,
        module_ids=module_ids,
    )
    results = {}

    for _, module in modules.iterrows():
        serial_number = str(module["SERIAL_NUMBER"])
        module_metrics = metrics[serial_number]

        flex_overhang = module["MODULE_FLEX_OVERHANGS_SENSOR"]
        flex_overhang_value = (
            None
            if pd.isna(flex_overhang)
            else bool(flex_overhang)
        )
        flex_overhang_pass = (
            None
            if flex_overhang_value is None
            else not flex_overhang_value
        )

        hv_mean = module_metrics["HV"]["MEAN"]
        lv_mean = module_metrics["LV"]["MEAN"]
        hv_mean_pass = (
            None
            if hv_mean is None
            else ASIC_MF_EDGE_MEAN_MIN
            <= hv_mean
            <= ASIC_MF_EDGE_MEAN_MAX
        )
        lv_mean_pass = (
            None
            if lv_mean is None
            else ASIC_MF_EDGE_MEAN_MIN
            <= lv_mean
            <= ASIC_MF_EDGE_MEAN_MAX
        )

        hv_rotation = _to_float_or_none(
            module["ROTATION_ANGLE_ASIC_MF_HV"]
        )
        lv_rotation = _to_float_or_none(
            module["ROTATION_ANGLE_ASIC_MF_LV"]
        )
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
