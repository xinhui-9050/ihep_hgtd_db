import pandas as pd
import pytest

from metrology.query import (
    get_module_data,
    search_modules,
    sort_modules_by_serial_number,
)


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
            "ASIC_MF_EDGE_OUTER_HV": [2.20, 2.50, 2.30],
            "ASIC_MF_EDGE_CENTER_HV": [2.00, 1.90, 2.10],
            "ASIC_MF_EDGE_OUTER_LV": [2.10, 2.20, 2.10],
            "ASIC_MF_EDGE_CENTER_LV": [1.90, 1.80, 2.00],
        }
    )


def test_get_module_data():
    result = get_module_data(make_test_data(), "M002")

    assert result == {
        "SERIAL_NUMBER": "M002",
        "BATCH": "1",
        "MODULE_LENGTH": 22.32,
        "MODULE_WIDTH": 40.42,
        "ASIC_MF_EDGE_OUTER_HV": 2.50,
        "ASIC_MF_EDGE_CENTER_HV": 1.90,
        "ASIC_MF_EDGE_OUTER_LV": 2.20,
        "ASIC_MF_EDGE_CENTER_LV": 1.80,
    }


def test_get_unknown_module_data():
    with pytest.raises(ValueError, match="Cannot find module"):
        get_module_data(make_test_data(), "UNKNOWN")


def test_search_modules_preserves_requested_order():
    result = search_modules(
        make_test_data(),
        module_ids=["M003", "M001"],
    )

    assert result["SERIAL_NUMBER"].tolist() == ["M003", "M001"]


def test_sort_modules_uses_numeric_sn_suffix_then_batch():
    df = pd.DataFrame(
        {
            "SERIAL_NUMBER": ["A010", "B002", "A002", "A001"],
            "BATCH": ["1", "2", "1", "9"],
        }
    )

    result = sort_modules_by_serial_number(df)

    assert result["SERIAL_NUMBER"].tolist() == [
        "A001",
        "A002",
        "B002",
        "A010",
    ]
