import json

import matplotlib
import pandas as pd
import pytest
from pydantic import ValidationError

matplotlib.use("Agg")

from metrology.tools import (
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
            "MODULE_WIDTH": [20.0, 20.1, 19.9],
            "ASIC_MF_EDGE_OUTER_HV": [2.1, 2.2, 2.3],
            "ASIC_MF_EDGE_CENTER_HV": [2.0, 2.1, 2.2],
            "ASIC_MF_EDGE_OUTER_LV": [2.3, 2.4, 2.5],
            "ASIC_MF_EDGE_CENTER_LV": [2.2, 2.3, 2.4],
        }
    )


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
