import pandas as pd
import pytest

from metrology.query import get_module_data, search_modules


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
        }
    )


def test_get_module_data():
    result = get_module_data(make_test_data(), "M002")

    assert result == {
        "SERIAL_NUMBER": "M002",
        "BATCH": "1",
        "MODULE_LENGTH": 22.32,
        "MODULE_WIDTH": 40.42,
    }


def test_get_unknown_module_data():
    with pytest.raises(ValueError, match="未找到模块"):
        get_module_data(make_test_data(), "UNKNOWN")


def test_search_modules_preserves_requested_order():
    result = search_modules(
        make_test_data(),
        module_ids=["M003", "M001"],
    )

    assert result["SERIAL_NUMBER"].tolist() == ["M003", "M001"]
