from __future__ import annotations

from pathlib import Path

import pandas as pd

from .asic_metrics import calculate_asic_mf_edge_metrics
from .module_query import search_modules
from .specifications import load_loading_specs


def _to_float_or_none(value: object) -> float | None:
    if pd.isna(value):
        return None

    return float(value)


def _to_boolean_or_none(value: object) -> bool | None:
    if pd.isna(value):
        return None

    return bool(value)


def _module_value(module: pd.Series, column: str) -> object:
    if column not in module.index:
        return pd.NA

    return module[column]


def _combine_pass_results(results: list[bool | None]) -> bool | None:
    if False in results:
        return False

    if None in results:
        return None

    return True


def _combine_bad_results(results: list[bool | None]) -> bool | None:
    if True in results:
        return True

    if None in results:
        return None

    return False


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


def _above_minimum(value: float, specification: dict[str, object]) -> bool:
    minimum = float(specification["minimum"])

    if specification["minimum_inclusive"]:
        return value >= minimum

    return value > minimum


def _passes_pull_force(
    value: float,
    specification: dict[str, object],
) -> bool:
    minimum = float(specification["minimum_pull_force"])

    if specification["minimum_pull_force_inclusive"]:
        return value >= minimum

    return value > minimum


def _enabled_pass(
    result: bool | None,
    specification: dict[str, object],
) -> bool | None:
    if not specification["enabled"]:
        return True

    return result


def build_module_detail_checks(
    values: dict,
    loading_checks: dict,
    specifications: dict,
) -> dict:
    """Supplement detail rows without changing aggregate loading classification.

    Raw edge points and their HV/LV aliases use the edge-mean specification;
    each raw sensor gap uses the average-gap range. Values are already in CSV
    units (mm for edges, um for gaps). No extra unit conversion is performed.
    """
    checks = {name: dict(check) for name, check in loading_checks.items()}

    def add_range_check(field: str, spec_name: str, source: str | None = None) -> None:
        specification = specifications[spec_name]
        value = _to_float_or_none(values.get(source or field))
        checks[field] = {
            "VALUE": value,
            "MIN": specification["minimum"],
            "MAX": specification["maximum"],
            "PASS": None if value is None else _within_range(value, specification),
            "ENABLED": specification["enabled"],
            "VISIBLE": specification["visible"],
        }

    for side in ("HV", "LV"):
        for position in ("OUTER", "CENTER"):
            source = f"ASIC_MF_EDGE_{position}_{side}"
            add_range_check(source, "asic_mf_edge_mean")
            add_range_check(f"{side}_{position}", "asic_mf_edge_mean", source)
    for field in ("GAP_SENSORS_CONNECTOR_SIDE", "GAP_SENSORS_WB_SIDE"):
        add_range_check(field, "average_sensor_gap")
    return checks


def classify_module_loading_status(
    df: pd.DataFrame,
    module_ids: list[str] | None = None,
    specs_path: str | Path | None = None,
) -> dict[str, dict[str, object]]:
    specifications = load_loading_specs(specs_path)["loading"]
    glue_spillage_spec = specifications["glue_spillage"]
    flex_overhang_spec = specifications["flex_overhang"]
    module_width_spec = specifications["module_width"]
    module_length_spec = specifications["module_length"]
    mean_spec = specifications["asic_mf_edge_mean"]
    rotation_spec = specifications["rotation_angle"]
    center_distance_spec = specifications["center_distance"]
    asic_gap_spec = specifications["asic_gap"]
    minimum_sensor_gap_spec = specifications["minimum_sensor_gap"]
    average_sensor_gap_spec = specifications["average_sensor_gap"]
    sensor_rotation_spec = specifications["sensor_rotation"]
    thickness_spec = specifications["module_thickness"]
    glue_weight_spec = specifications["glue_weight"]
    wire_bond_spec = specifications["wire_bond"]
    metrics = calculate_asic_mf_edge_metrics(df, module_ids=module_ids)
    modules = search_modules(df, module_ids=module_ids)
    results = {}

    for _, module in modules.iterrows():
        serial_number = str(module["SERIAL_NUMBER"])
        module_metrics = metrics[serial_number]

        glue_wb = _to_boolean_or_none(_module_value(module, "GLUE_WB"))
        glue_side = _to_boolean_or_none(_module_value(module, "GLUE_SIDE"))
        glue_hv = _to_boolean_or_none(_module_value(module, "GLUE_HV"))
        glue_wb_pass = (
            None
            if glue_wb is None
            else glue_wb == glue_spillage_spec["required_value"]
        )
        glue_side_pass = (
            None
            if glue_side is None
            else glue_side == glue_spillage_spec["required_value"]
        )
        glue_hv_pass = (
            None
            if glue_hv is None
            else glue_hv == glue_spillage_spec["required_value"]
        )

        flex_overhang_value = _to_boolean_or_none(
            _module_value(module, "MODULE_FLEX_OVERHANGS_SENSOR")
        )
        flex_overhang_pass = (
            None
            if flex_overhang_value is None
            else flex_overhang_value == flex_overhang_spec["required_value"]
        )

        module_width = _to_float_or_none(
            _module_value(module, "MODULE_WIDTH")
        )
        module_width_pass = (
            None
            if module_width is None
            else _within_range(module_width, module_width_spec)
        )

        module_length = _to_float_or_none(
            _module_value(module, "MODULE_LENGTH")
        )
        module_length_pass = (
            None
            if module_length is None
            else _within_range(module_length, module_length_spec)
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

        hv_rotation = _to_float_or_none(
            _module_value(module, "ROTATION_ANGLE_ASIC_MF_HV")
        )
        lv_rotation = _to_float_or_none(
            _module_value(module, "ROTATION_ANGLE_ASIC_MF_LV")
        )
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
            _module_value(module, "DISTANCE_CENTER_MF_HYBRIDS")
        )
        center_distance_pass = (
            None
            if center_distance is None
            else _within_absolute_limit(center_distance, center_distance_spec)
        )

        asic_gap = _to_float_or_none(_module_value(module, "ASIC_GAP"))
        asic_gap_pass = (
            None
            if asic_gap is None
            else _within_range(asic_gap, asic_gap_spec)
        )

        sensor_gap_connector = _to_float_or_none(
            _module_value(module, "GAP_SENSORS_CONNECTOR_SIDE")
        )
        sensor_gap_wb = _to_float_or_none(
            _module_value(module, "GAP_SENSORS_WB_SIDE")
        )
        if sensor_gap_connector is None or sensor_gap_wb is None:
            minimum_sensor_gap = None
            average_sensor_gap = None
        else:
            minimum_sensor_gap = min(sensor_gap_connector, sensor_gap_wb)
            average_sensor_gap = (
                sensor_gap_connector + sensor_gap_wb
            ) / 2
        minimum_sensor_gap_pass = (
            None
            if minimum_sensor_gap is None
            else _above_minimum(
                minimum_sensor_gap,
                minimum_sensor_gap_spec,
            )
        )
        average_sensor_gap_pass = (
            None
            if average_sensor_gap is None
            else _within_range(
                average_sensor_gap,
                average_sensor_gap_spec,
            )
        )
        sensor_rotation = _to_float_or_none(
            _module_value(module, "ROTATION_ANGLE_SENSORS")
        )
        sensor_rotation_pass = (
            None
            if sensor_rotation is None
            else _within_absolute_limit(
                sensor_rotation,
                sensor_rotation_spec,
            )
        )

        thickness_values = {
            name: _to_float_or_none(_module_value(module, name))
            for name in [
                "THICKNESS_HV_C",
                "THICKNESS_HV_WB",
                "THICKNESS_LV_C",
                "THICKNESS_LV_WB",
            ]
        }
        thickness_passes = {
            name: (
                None
                if value is None
                else _within_range(value, thickness_spec)
            )
            for name, value in thickness_values.items()
        }

        glue_weight = _to_float_or_none(
            _module_value(module, "GLUE_WEIGHT")
        )
        glue_weight_pass = (
            None
            if glue_weight is None
            else _within_range(glue_weight, glue_weight_spec)
        )

        wb_failed = _to_boolean_or_none(
            _module_value(module, "WB_FAILED")
        )
        wb_failed_pass = (
            None
            if wb_failed is None
            else wb_failed == wire_bond_spec["failed_required_value"]
        )
        pull_test_asic_0 = _to_float_or_none(
            _module_value(module, "PULL_TEST_ASIC_0")
        )
        pull_test_asic_1 = _to_float_or_none(
            _module_value(module, "PULL_TEST_ASIC_1")
        )
        pull_test_asic_0_pass = (
            None
            if pull_test_asic_0 is None
            else _passes_pull_force(pull_test_asic_0, wire_bond_spec)
        )
        pull_test_asic_1_pass = (
            None
            if pull_test_asic_1 is None
            else _passes_pull_force(pull_test_asic_1, wire_bond_spec)
        )

        if glue_spillage_spec["enabled"]:
            glue_spillage_good = _combine_pass_results(
                [glue_wb_pass, glue_side_pass, glue_hv_pass]
            )
            glue_spillage_spare = _combine_pass_results(
                [glue_wb_pass, glue_hv_pass]
            )
            glue_spillage_bad = _combine_bad_results(
                [
                    None if glue_wb is None else glue_wb,
                    None if glue_hv is None else glue_hv,
                ]
            )
        else:
            glue_spillage_good = True
            glue_spillage_spare = True
            glue_spillage_bad = False
        module_dimensions_good = _combine_pass_results(
            [
                _enabled_pass(module_width_pass, module_width_spec),
                _enabled_pass(module_length_pass, module_length_spec),
                _enabled_pass(asic_gap_pass, asic_gap_spec),
            ]
        )
        hybrid_specifications = [
            flex_overhang_spec,
            mean_spec,
            rotation_spec,
            center_distance_spec,
        ]
        hybrid_alignment_good = _combine_pass_results(
            [
                _enabled_pass(flex_overhang_pass, flex_overhang_spec),
                _enabled_pass(hv_mean_pass, mean_spec),
                _enabled_pass(lv_mean_pass, mean_spec),
                _enabled_pass(hv_rotation_pass, rotation_spec),
                _enabled_pass(lv_rotation_pass, rotation_spec),
                _enabled_pass(center_distance_pass, center_distance_spec),
            ]
        )
        if (
            any(
                specification["enabled"]
                for specification in hybrid_specifications
            )
            and wire_bond_spec["enabled"]
        ):
            hybrid_alignment_spare = wb_failed_pass
            hybrid_alignment_bad = None if wb_failed is None else wb_failed
        else:
            hybrid_alignment_spare = True
            hybrid_alignment_bad = False
        sensor_gap_good = _combine_pass_results(
            [
                _enabled_pass(
                    minimum_sensor_gap_pass,
                    minimum_sensor_gap_spec,
                ),
                _enabled_pass(
                    average_sensor_gap_pass,
                    average_sensor_gap_spec,
                ),
                _enabled_pass(sensor_rotation_pass, sensor_rotation_spec),
            ]
        )
        sensor_gap_spare = _enabled_pass(
            minimum_sensor_gap_pass,
            minimum_sensor_gap_spec,
        )
        sensor_gap_bad = (
            False
            if not minimum_sensor_gap_spec["enabled"]
            else (
                None
                if minimum_sensor_gap is None
                else minimum_sensor_gap < minimum_sensor_gap_spec["minimum"]
            )
        )
        thickness_good = _enabled_pass(
            _combine_pass_results(list(thickness_passes.values())),
            thickness_spec,
        )
        if wire_bond_spec["enabled"]:
            wire_bond_good = _combine_pass_results(
                [
                    wb_failed_pass,
                    pull_test_asic_0_pass,
                    pull_test_asic_1_pass,
                ]
            )
            wire_bond_spare = wb_failed_pass
            wire_bond_bad = None if wb_failed is None else wb_failed
        else:
            wire_bond_good = True
            wire_bond_spare = True
            wire_bond_bad = False

        sections = {
            "GLUE_SPILLAGE": {
                "ENABLED": glue_spillage_spec["enabled"],
                "GOOD_FOR_LOADING": glue_spillage_good,
                "GOOD_AS_SPARE": glue_spillage_spare,
                "BAD": glue_spillage_bad,
            },
            "MODULE_DIMENSIONS": {
                "ENABLED": any(
                    specification["enabled"]
                    for specification in [
                        module_width_spec,
                        module_length_spec,
                        asic_gap_spec,
                    ]
                ),
                "GOOD_FOR_LOADING": module_dimensions_good,
                "GOOD_AS_SPARE": True,
                "BAD": False,
            },
            "HYBRIDS_TO_FLEX_ALIGNMENT": {
                "ENABLED": any(
                    specification["enabled"]
                    for specification in hybrid_specifications
                ),
                "GOOD_FOR_LOADING": hybrid_alignment_good,
                "GOOD_AS_SPARE": hybrid_alignment_spare,
                "BAD": hybrid_alignment_bad,
            },
            "INTER_SENSOR_GAP": {
                "ENABLED": any(
                    specification["enabled"]
                    for specification in [
                        minimum_sensor_gap_spec,
                        average_sensor_gap_spec,
                        sensor_rotation_spec,
                    ]
                ),
                "GOOD_FOR_LOADING": sensor_gap_good,
                "GOOD_AS_SPARE": sensor_gap_spare,
                "BAD": sensor_gap_bad,
            },
            "ASSEMBLY_THICKNESS": {
                "ENABLED": thickness_spec["enabled"],
                "GOOD_FOR_LOADING": thickness_good,
                "GOOD_AS_SPARE": True,
                "BAD": False,
            },
            "MODULE_WEIGHT": {
                "ENABLED": glue_weight_spec["enabled"],
                "GOOD_FOR_LOADING": _enabled_pass(
                    glue_weight_pass,
                    glue_weight_spec,
                ),
                "GOOD_AS_SPARE": True,
                "BAD": False,
            },
            "WIRE_BOND_TESTS": {
                "ENABLED": wire_bond_spec["enabled"],
                "GOOD_FOR_LOADING": wire_bond_good,
                "GOOD_AS_SPARE": wire_bond_spare,
                "BAD": wire_bond_bad,
            },
        }

        loading_pass = _combine_pass_results(
            [
                section["GOOD_FOR_LOADING"]
                for section in sections.values()
            ]
        )
        spare_pass = _combine_pass_results(
            [
                True
                if section["GOOD_FOR_LOADING"] is True
                else section["GOOD_AS_SPARE"]
                for section in sections.values()
            ]
        )
        bad_pass = _combine_bad_results(
            [section["BAD"] for section in sections.values()]
        )

        if bad_pass is True:
            status = "BAD"
        elif loading_pass is True:
            status = "GOOD_FOR_LOADING"
        elif loading_pass is False and spare_pass is True:
            status = "GOOD_AS_SPARE"
        else:
            status = "UNKNOWN"

        effective_loading_pass = (
            False if bad_pass is True else loading_pass
        )

        results[serial_number] = {
            "BATCH": None if pd.isna(module["BATCH"]) else str(module["BATCH"]),
            "STATUS": status,
            "PASS": effective_loading_pass,
            "SECTIONS": sections,
            "CHECKS": {
                "GLUE_WB": {
                    "VALUE": glue_wb,
                    "REQUIRED": glue_spillage_spec["required_value"],
                    "PASS": glue_wb_pass,
                },
                "GLUE_SIDE": {
                    "VALUE": glue_side,
                    "REQUIRED": glue_spillage_spec["required_value"],
                    "PASS": glue_side_pass,
                },
                "GLUE_HV": {
                    "VALUE": glue_hv,
                    "REQUIRED": glue_spillage_spec["required_value"],
                    "PASS": glue_hv_pass,
                },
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
                "MODULE_LENGTH": {
                    "VALUE": module_length,
                    "MIN": module_length_spec["minimum"],
                    "MAX": module_length_spec["maximum"],
                    "PASS": module_length_pass,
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
                    "MIN": -rotation_spec["maximum_absolute"],
                    "MAX": rotation_spec["maximum_absolute"],
                    "PASS": hv_rotation_pass,
                },
                "LV_ROTATION": {
                    "VALUE": lv_rotation,
                    "MIN": -rotation_spec["maximum_absolute"],
                    "MAX": rotation_spec["maximum_absolute"],
                    "PASS": lv_rotation_pass,
                },
                "CENTER_DISTANCE": {
                    "VALUE": center_distance,
                    "MIN": -center_distance_spec["maximum_absolute"],
                    "MAX": center_distance_spec["maximum_absolute"],
                    "PASS": center_distance_pass,
                },
                "ASIC_GAP": {
                    "VALUE": asic_gap,
                    "MIN": asic_gap_spec["minimum"],
                    "MAX": asic_gap_spec["maximum"],
                    "PASS": asic_gap_pass,
                },
                "MINIMUM_SENSOR_GAP": {
                    "VALUE": minimum_sensor_gap,
                    "MIN": minimum_sensor_gap_spec["minimum"],
                    "PASS": minimum_sensor_gap_pass,
                },
                "AVERAGE_SENSOR_GAP": {
                    "VALUE": average_sensor_gap,
                    "MIN": average_sensor_gap_spec["minimum"],
                    "MAX": average_sensor_gap_spec["maximum"],
                    "PASS": average_sensor_gap_pass,
                },
                "SENSOR_ROTATION": {
                    "VALUE": sensor_rotation,
                    "MIN": -sensor_rotation_spec["maximum_absolute"],
                    "MAX": sensor_rotation_spec["maximum_absolute"],
                    "PASS": sensor_rotation_pass,
                },
                **{
                    name: {
                        "VALUE": thickness_values[name],
                        "MIN": thickness_spec["minimum"],
                        "MAX": thickness_spec["maximum"],
                        "PASS": thickness_passes[name],
                    }
                    for name in thickness_values
                },
                "GLUE_WEIGHT": {
                    "VALUE": glue_weight,
                    "MIN": glue_weight_spec["minimum"],
                    "MAX": glue_weight_spec["maximum"],
                    "PASS": glue_weight_pass,
                },
                "WB_FAILED": {
                    "VALUE": wb_failed,
                    "REQUIRED": wire_bond_spec["failed_required_value"],
                    "PASS": wb_failed_pass,
                },
                "PULL_TEST_ASIC_0": {
                    "VALUE": pull_test_asic_0,
                    "MIN": wire_bond_spec["minimum_pull_force"],
                    "PASS": pull_test_asic_0_pass,
                },
                "PULL_TEST_ASIC_1": {
                    "VALUE": pull_test_asic_1,
                    "MIN": wire_bond_spec["minimum_pull_force"],
                    "PASS": pull_test_asic_1_pass,
                },
            },
        }

        check_specifications = {
            "GLUE_WB": glue_spillage_spec,
            "GLUE_SIDE": glue_spillage_spec,
            "GLUE_HV": glue_spillage_spec,
            "FLEX_OVERHANG": flex_overhang_spec,
            "MODULE_WIDTH": module_width_spec,
            "MODULE_LENGTH": module_length_spec,
            "HV_MEAN": mean_spec,
            "LV_MEAN": mean_spec,
            "HV_ROTATION": rotation_spec,
            "LV_ROTATION": rotation_spec,
            "CENTER_DISTANCE": center_distance_spec,
            "ASIC_GAP": asic_gap_spec,
            "MINIMUM_SENSOR_GAP": minimum_sensor_gap_spec,
            "AVERAGE_SENSOR_GAP": average_sensor_gap_spec,
            "SENSOR_ROTATION": sensor_rotation_spec,
            "THICKNESS_HV_C": thickness_spec,
            "THICKNESS_HV_WB": thickness_spec,
            "THICKNESS_LV_C": thickness_spec,
            "THICKNESS_LV_WB": thickness_spec,
            "GLUE_WEIGHT": glue_weight_spec,
            "WB_FAILED": wire_bond_spec,
            "PULL_TEST_ASIC_0": wire_bond_spec,
            "PULL_TEST_ASIC_1": wire_bond_spec,
        }

        for check_name, specification in check_specifications.items():
            results[serial_number]["CHECKS"][check_name].update(
                {
                    "ENABLED": specification["enabled"],
                    "VISIBLE": specification["visible"],
                }
            )

    return results
