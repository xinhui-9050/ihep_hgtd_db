import json

import pandas as pd
import pytest

from metrology.asic_metrics import (
    calculate_asic_mf_edge_metrics,
    check_asic_mf_edge_spec,
)
from metrology.loading import classify_module_loading_status
from metrology.specifications import load_loading_specs
from metrology.statistics import calculate_dimension_statistics


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
            "GLUE_WB": [False, True, False],
            "GLUE_SIDE": [False, False, False],
            "GLUE_HV": [False, False, False],
            "ASIC_MF_EDGE_OUTER_HV": [2.20, 2.50, 2.30],
            "ASIC_MF_EDGE_CENTER_HV": [2.00, 1.90, 2.10],
            "ASIC_MF_EDGE_OUTER_LV": [2.10, 2.20, 2.10],
            "ASIC_MF_EDGE_CENTER_LV": [1.90, 1.80, 2.00],
            "MODULE_FLEX_OVERHANGS_SENSOR": [False, True, False],
            "ROTATION_ANGLE_ASIC_MF_HV": [0.05, 0.02, 0.10],
            "ROTATION_ANGLE_ASIC_MF_LV": [-0.05, 0.02, 0.01],
            "DISTANCE_CENTER_MF_HYBRIDS": [0.05, 0.05, 0.05],
            "ASIC_GAP": [350.0, 350.0, 350.0],
            "GAP_SENSORS_CONNECTOR_SIDE": [50.0, 150.0, 150.0],
            "GAP_SENSORS_WB_SIDE": [150.0, 150.0, 150.0],
            "ROTATION_ANGLE_SENSORS": [0.05, 0.05, 0.05],
            "THICKNESS_HV_C": [1.70, 1.70, 1.70],
            "THICKNESS_HV_WB": [1.70, 1.70, 1.70],
            "THICKNESS_LV_C": [1.70, 1.70, 1.70],
            "THICKNESS_LV_WB": [1.70, 1.70, 1.70],
            "GLUE_WEIGHT": [10.0, 10.0, 10.0],
            "WB_FAILED": [False, False, False],
            "PULL_TEST_ASIC_0": [8.0, 8.0, 8.0],
            "PULL_TEST_ASIC_1": [9.0, 9.0, 9.0],
        }
    )


def test_calculate_all_dimension_statistics():
    result = calculate_dimension_statistics(make_test_data())

    assert result["BATCH"] is None
    assert result["MODULE_COUNT"] == 3
    assert result["MODULE_LENGTH"]["MEAN"] == pytest.approx(22.32)
    assert result["MODULE_WIDTH"]["MEAN"] == pytest.approx(40.42)


def test_calculate_batch_dimension_statistics():
    result = calculate_dimension_statistics(make_test_data(), batch="1")

    assert result["BATCH"] == "1"
    assert result["MODULE_COUNT"] == 2
    assert result["MODULE_LENGTH"]["MEAN"] == pytest.approx(22.31)
    assert result["MODULE_WIDTH"]["MEAN"] == pytest.approx(40.41)


def test_calculate_asic_mf_edge_metrics():
    result = calculate_asic_mf_edge_metrics(
        make_test_data(),
        module_ids=["M003", "M001"],
    )

    assert list(result) == ["M003", "M001"]
    assert result["M001"]["HV"]["MEAN"] == pytest.approx(2.10)
    assert result["M001"]["HV"]["DIFFERENCE"] == pytest.approx(0.20)
    assert result["M001"]["LV"]["MEAN"] == pytest.approx(2.00)
    assert result["M001"]["LV"]["DIFFERENCE"] == pytest.approx(0.20)


def test_check_asic_mf_edge_spec():
    result = check_asic_mf_edge_spec(
        make_test_data(),
        module_ids=["M001", "M002"],
        hv_mean_min=2.00,
        hv_mean_max=2.30,
        lv_mean_min=1.90,
        lv_mean_max=2.10,
        hv_max_abs_difference=0.25,
        lv_max_abs_difference=0.25,
    )

    assert result["M001"]["PASS"] is True
    assert result["M002"]["PASS"] is False
    assert result["M002"]["HV"]["DIFFERENCE_PASS"] is False


def test_classify_module_loading_status():
    result = classify_module_loading_status(
        make_test_data(),
        module_ids=["M001", "M002", "M003"],
    )

    assert result["M001"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M001"]["PASS"] is True
    assert result["M002"]["STATUS"] == "BAD"
    assert result["M002"]["CHECKS"]["GLUE_WB"]["PASS"] is False
    assert result["M003"]["STATUS"] == "GOOD_AS_SPARE"
    assert result["M003"]["CHECKS"]["HV_ROTATION"]["PASS"] is False


@pytest.mark.parametrize("module_width", [40.28, 40.53])
def test_loading_status_accepts_module_width_boundaries(module_width):
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "MODULE_WIDTH"] = module_width

    result = classify_module_loading_status(data, module_ids=["M001"])

    assert result["M001"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"] == {
        "VALUE": module_width,
        "MIN": 40.28,
        "MAX": 40.53,
        "PASS": True,
        "ENABLED": True,
        "VISIBLE": True,
    }


@pytest.mark.parametrize("module_width", [40.279, 40.531])
def test_loading_status_rejects_module_width_outside_range(module_width):
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "MODULE_WIDTH"] = module_width

    result = classify_module_loading_status(data, module_ids=["M001"])

    assert result["M001"]["STATUS"] == "GOOD_AS_SPARE"
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"]["PASS"] is False


def test_missing_module_width_produces_unknown_without_other_failure():
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "MODULE_WIDTH"] = float("nan")

    result = classify_module_loading_status(data, module_ids=["M001"])

    assert result["M001"]["STATUS"] == "UNKNOWN"
    assert result["M001"]["PASS"] is None
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"] == {
        "VALUE": None,
        "MIN": 40.28,
        "MAX": 40.53,
        "PASS": None,
        "ENABLED": True,
        "VISIBLE": True,
    }


def test_missing_module_width_does_not_hide_other_failure():
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M002", "MODULE_WIDTH"] = float("nan")

    result = classify_module_loading_status(data, module_ids=["M002"])

    assert result["M002"]["STATUS"] == "BAD"
    assert result["M002"]["CHECKS"]["MODULE_WIDTH"]["PASS"] is None
    assert result["M002"]["CHECKS"]["FLEX_OVERHANG"]["PASS"] is False


def test_loading_status_uses_external_specs(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["rotation_angle"]["maximum_absolute"] = 0.11
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")

    result = classify_module_loading_status(
        make_test_data(),
        module_ids=["M003"],
        specs_path=path,
    )

    assert result["M003"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M003"]["CHECKS"]["HV_ROTATION"] == {
        "VALUE": 0.1,
        "MIN": -0.11,
        "MAX": 0.11,
        "PASS": True,
        "ENABLED": True,
        "VISIBLE": True,
    }


def test_sensor_gap_minimum_equal_to_50_is_good():
    result = classify_module_loading_status(
        make_test_data(),
        module_ids=["M001"],
    )

    assert result["M001"]["CHECKS"]["MINIMUM_SENSOR_GAP"] == {
        "VALUE": 50.0,
        "MIN": 50.0,
        "PASS": True,
        "ENABLED": True,
        "VISIBLE": True,
    }
    assert result["M001"]["CHECKS"]["AVERAGE_SENSOR_GAP"]["VALUE"] == 100.0


def test_missing_disabled_glue_weight_does_not_change_status():
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "GLUE_WEIGHT"] = float("nan")

    result = classify_module_loading_status(data, module_ids=["M001"])

    assert result["M001"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M001"]["CHECKS"]["GLUE_WEIGHT"]["PASS"] is None
    assert result["M001"]["CHECKS"]["GLUE_WEIGHT"]["ENABLED"] is False


def test_missing_enabled_glue_weight_produces_unknown(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["glue_weight"]["enabled"] = True
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "GLUE_WEIGHT"] = float("nan")

    result = classify_module_loading_status(
        data,
        module_ids=["M001"],
        specs_path=path,
    )

    assert result["M001"]["STATUS"] == "UNKNOWN"
    assert result["M001"]["PASS"] is None


def test_disabled_failing_spec_does_not_change_status(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["module_width"]["enabled"] = False
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "MODULE_WIDTH"] = 99.0

    result = classify_module_loading_status(
        data,
        module_ids=["M001"],
        specs_path=path,
    )

    assert result["M001"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"]["PASS"] is False
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"]["ENABLED"] is False


def test_hidden_spec_still_participates_in_status(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["module_width"]["visible"] = False
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "MODULE_WIDTH"] = 99.0

    result = classify_module_loading_status(
        data,
        module_ids=["M001"],
        specs_path=path,
    )

    assert result["M001"]["STATUS"] == "GOOD_AS_SPARE"
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"]["VISIBLE"] is False
    assert result["M001"]["CHECKS"]["MODULE_WIDTH"]["ENABLED"] is True


def test_disabled_wire_bond_does_not_change_status():
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "WB_FAILED"] = True

    result = classify_module_loading_status(data, module_ids=["M001"])

    assert result["M001"]["STATUS"] == "GOOD_FOR_LOADING"
    assert result["M001"]["CHECKS"]["WB_FAILED"]["PASS"] is False
    assert result["M001"]["CHECKS"]["WB_FAILED"]["ENABLED"] is False


def test_enabled_failed_wire_bond_is_bad(tmp_path):
    specifications = load_loading_specs()
    specifications["loading"]["wire_bond"]["enabled"] = True
    path = tmp_path / "loading_specs.json"
    path.write_text(json.dumps(specifications), encoding="utf-8")
    data = make_test_data()
    data.loc[data["SERIAL_NUMBER"] == "M001", "WB_FAILED"] = True

    result = classify_module_loading_status(
        data,
        module_ids=["M001"],
        specs_path=path,
    )

    assert result["M001"]["STATUS"] == "BAD"
    assert result["M001"]["PASS"] is False
    assert result["M001"]["SECTIONS"]["HYBRIDS_TO_FLEX_ALIGNMENT"][
        "BAD"
    ] is True
