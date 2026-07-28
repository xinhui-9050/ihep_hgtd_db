import pandas as pd
import pytest

from metrology.analysis import calculate_dimension_statistics


def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002", "M003"],
            "BATCH": ["1", "1", "2"],
            "MODULE_LENGTH": [22.30, 22.32, 22.34],
            "MODULE_WIDTH": [40.40, 40.42, 40.44],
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
