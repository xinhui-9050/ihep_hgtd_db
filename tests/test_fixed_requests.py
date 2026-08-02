import pandas as pd
import pytest

from metrology.fixed_requests import (
    DIMENSION_STATISTICS_REQUEST,
    MODULE_DATA_REQUEST,
    run_fixed_request,
)


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002"],
            "BATCH": ["1", "1"],
            "MODULE_LENGTH": [22.30, 22.34],
            "MODULE_WIDTH": [40.40, 40.44],
            "ASIC_MF_EDGE_OUTER_HV": [2.20, 2.30],
            "ASIC_MF_EDGE_CENTER_HV": [2.00, 2.10],
            "ASIC_MF_EDGE_OUTER_LV": [2.10, 2.20],
            "ASIC_MF_EDGE_CENTER_LV": [1.90, 2.00],
        }
    )


def test_run_module_data_request():
    result = run_fixed_request(
        make_test_data(),
        MODULE_DATA_REQUEST,
        ["M002", "M001"],
    )

    assert result.tool_name == "get_module_data"
    assert list(result.data["modules"]) == ["M002", "M001"]


def test_run_dimension_statistics_request():
    result = run_fixed_request(
        make_test_data(),
        DIMENSION_STATISTICS_REQUEST,
        ["M001", "M002"],
    )

    assert result.tool_name == "get_statistics"
    assert result.data["statistics"]["MODULE_COUNT"] == 2


def test_unknown_fixed_request_is_rejected():
    with pytest.raises(ValueError, match="不支持的固定需求"):
        run_fixed_request(
            make_test_data(),
            "随便分析一下",
            ["M001"],
        )
