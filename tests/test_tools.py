import json

import matplotlib
import pandas as pd
import pytest
from pydantic import ValidationError

matplotlib.use("Agg")

from tooling.registry import (
    execute_tool,
    get_tool_definitions,
)


@pytest.fixture
def sample_df():
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["B1", "B1", "B2"],
            "MODULE_LENGTH": [40.0, 40.2, 39.8],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
            "ASIC_MF_EDGE_OUTER_HV": [2.1, 2.2, 2.3],
            "ASIC_MF_EDGE_CENTER_HV": [2.0, 2.1, 2.2],
            "ASIC_MF_EDGE_OUTER_LV": [2.3, 2.4, 2.5],
            "ASIC_MF_EDGE_CENTER_LV": [2.2, 2.3, 2.4],
            "MODULE_FLEX_OVERHANGS_SENSOR": [False, False, True],
            "ROTATION_ANGLE_ASIC_MF_HV": [0.01, 0.02, 0.03],
            "ROTATION_ANGLE_ASIC_MF_LV": [0.01, 0.02, 0.03],
            "DISTANCE_CENTER_MF_HYBRIDS": [0.01, 0.02, 0.03],
        }
    )


def test_select_exact_module(sample_df):
    result = execute_tool(
        sample_df,
        "select_modules",
        {
            "selection_type": "serial_numbers",
            "module_ids": ["M002"],
        },
    )

    assert result.figure is None
    assert result.data["module_ids"] == ["M002"]


def test_select_module_range(sample_df):
    result = execute_tool(
        sample_df,
        "select_modules",
        {
            "selection_type": "serial_number_range",
            "start_suffix": 1,
            "end_suffix": 2,
        },
    )

    assert result.data["module_ids"] == ["M001", "M002"]


def test_single_range_bound_selects_one_suffix(sample_df):
    result = execute_tool(
        sample_df,
        "select_modules",
        {
            "selection_type": "serial_number_range",
            "start_suffix": 2,
        },
    )

    assert result.data["criteria"]["end_suffix"] == 2
    assert result.data["module_ids"] == ["M002"]


def test_select_all_modules(sample_df):
    result = execute_tool(
        sample_df,
        "select_modules",
        {"selection_type": "all"},
    )

    assert result.data["module_ids"] == ["M001", "M002", "M003"]


def test_select_modules_by_raw_and_derived_conditions(sample_df):
    result = execute_tool(
        sample_df,
        "select_modules",
        {
            "selection_type": "conditions",
            "conditions": [
                {
                    "field": "MODULE_LENGTH",
                    "operator": "ge",
                    "value": 40.0,
                },
                {
                    "field": "ASIC_MF_EDGE_HV_MEAN",
                    "operator": "le",
                    "value": 2.15,
                },
            ],
        },
    )

    assert result.data["module_ids"] == ["M001"]


def test_select_modules_by_loading_status(sample_df):
    data = sample_df.copy()
    data["MODULE_LENGTH"] = [22.30, 22.31, 22.32]
    data["GLUE_WB"] = False
    data["GLUE_SIDE"] = False
    data["GLUE_HV"] = False
    data["ASIC_GAP"] = 350.0
    data["GAP_SENSORS_CONNECTOR_SIDE"] = 100.0
    data["GAP_SENSORS_WB_SIDE"] = 150.0
    data["ROTATION_ANGLE_SENSORS"] = 0.01
    data["THICKNESS_HV_C"] = 1.70
    data["THICKNESS_HV_WB"] = 1.70
    data["THICKNESS_LV_C"] = 1.70
    data["THICKNESS_LV_WB"] = 1.70
    data["GLUE_WEIGHT"] = 10.0
    data["WB_FAILED"] = False
    data["PULL_TEST_ASIC_0"] = 8.0
    data["PULL_TEST_ASIC_1"] = 9.0
    result = execute_tool(
        data,
        "select_modules",
        {
            "selection_type": "conditions",
            "conditions": [
                {
                    "field": "LOADING_STATUS",
                    "operator": "eq",
                    "value": "GOOD_FOR_LOADING",
                }
            ],
        },
    )

    assert result.data["module_ids"] == ["M001", "M002"]


def test_get_module_data_preserves_requested_order(sample_df):
    result = execute_tool(
        sample_df,
        "get_module_data",
        {"module_ids": ["M003", "M001"]},
    )

    assert result.figure is None
    assert result.data["module_count"] == 2
    assert list(result.data["modules"]) == ["M003", "M001"]
    assert result.data["modules"]["M003"]["MODULE_LENGTH"] == 39.8


def test_get_statistics_uses_selected_modules(sample_df):
    result = execute_tool(
        sample_df,
        "get_statistics",
        {"module_ids": ["M001", "M002"]},
    )

    statistics = result.data["statistics"]
    assert statistics["MODULE_COUNT"] == 2
    assert statistics["MODULE_LENGTH"]["MEAN"] == pytest.approx(40.1)


def test_get_statistics_can_return_asic_metrics(sample_df):
    result = execute_tool(
        sample_df,
        "get_statistics",
        {
            "module_ids": ["M002"],
            "statistics_type": "asic_mf_edge_metrics",
        },
    )

    statistics = result.data["statistics"]
    assert result.data["statistics_type"] == "asic_mf_edge_metrics"
    assert statistics["M002"]["HV"]["MEAN"] == pytest.approx(2.15)
    assert statistics["M002"]["LV"]["DIFFERENCE"] == pytest.approx(0.1)


def test_create_plot_returns_figure_separately(sample_df):
    result = execute_tool(
        sample_df,
        "create_plot",
        {
            "module_ids": ["M002", "M003"],
            "plot_type": "asic_mf_edge",
        },
    )

    assert result.figure is not None
    assert result.data["plot_type"] == "asic_mf_edge"
    assert result.to_llm_payload() == {
        "tool_name": "create_plot",
        "data": {
            "plot_type": "asic_mf_edge",
            "module_count": 2,
            "module_ids": ["M002", "M003"],
        },
    }


def test_duplicate_module_ids_are_rejected(sample_df):
    with pytest.raises(ValidationError):
        execute_tool(
            sample_df,
            "get_module_data",
            {"module_ids": ["M001", "M001"]},
        )


def test_missing_module_is_rejected(sample_df):
    with pytest.raises(ValueError, match="Modules not found: M999"):
        execute_tool(
            sample_df,
            "get_statistics",
            {"module_ids": ["M999"]},
        )


def test_unknown_tool_is_rejected(sample_df):
    with pytest.raises(ValueError, match="Unknown tool"):
        execute_tool(sample_df, "unknown", {})


def test_tool_definitions_include_input_schemas():
    definitions = get_tool_definitions()

    assert [definition["name"] for definition in definitions] == [
        "select_modules",
        "get_module_data",
        "get_statistics",
        "create_plot",
    ]
    assert all("input_schema" in definition for definition in definitions)


def test_tool_result_payload_is_json_serializable(sample_df):
    result = execute_tool(
        sample_df,
        "get_statistics",
        {"module_ids": ["M001", "M002"]},
    )

    json.dumps(result.to_llm_payload(), allow_nan=False)


def test_extra_arguments_are_rejected(sample_df):
    with pytest.raises(ValidationError):
        execute_tool(
            sample_df,
            "get_module_data",
            {
                "module_ids": ["M001"],
                "unexpected": True,
            },
        )


def test_invalid_selection_range_is_rejected(sample_df):
    with pytest.raises(ValidationError):
        execute_tool(
            sample_df,
            "select_modules",
            {
                "selection_type": "serial_number_range",
                "start_suffix": 3,
                "end_suffix": 1,
            },
        )
