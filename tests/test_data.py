import pandas as pd

from metrology.module_query import search_modules

def make_test_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["20WMOHP1000020", "20WMOHP1000022", "20WMOHP1000024"],
            "BATCH": ["1", "1", "2"],
            "MODULE_WIDTH": [40.42838, 40.40852, 40.47008],
            "MODULE_LENGTH": [22.307, 22.30738, 22.30741],
        }
    )

def test_search_one_module():
    df = make_test_data()

    result = search_modules(
        df,
        module_ids=["20WMOHP1000022"],
    )

    assert len(result) == 1
    assert result.iloc[0]["SERIAL_NUMBER"] == "20WMOHP1000022"


def test_search_multiple_modules():
    df = make_test_data()

    result = search_modules(
        df,
        module_ids=["20WMOHP1000020", "20WMOHP1000024"],
    )

    assert result["SERIAL_NUMBER"].tolist() == ["20WMOHP1000020", "20WMOHP1000024"]


def test_search_by_batch():
    df = make_test_data()

    result = search_modules(
        df,
        batch="1",
    )

    assert result["SERIAL_NUMBER"].tolist() == ["20WMOHP1000020", "20WMOHP1000022"]


def test_unknown_module_returns_empty_result():
    df = make_test_data()

    result = search_modules(
        df,
        module_ids=["UNKNOWN"],
    )

    assert result.empty
