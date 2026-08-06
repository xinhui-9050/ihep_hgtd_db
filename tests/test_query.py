import pandas as pd
import pytest

from metrology.module_query import (
    get_module_data,
    search_modules,
    select_module_serial_numbers,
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


def test_select_modules_by_inclusive_sn_suffix_range():
    result = select_module_serial_numbers(
        make_test_data(),
        selection_type="serial_number_range",
        start_suffix=1,
        end_suffix=2,
    )

    assert result == ["M001", "M002"]


def test_short_sn_range_matches_final_sequence_digits():
    df = pd.DataFrame(
        {
            "SERIAL_NUMBER": [
                "20WMOHP1000019",
                "20WMOHP1000020",
                "20WMOHP1000021",
                "20WMOHP1000024",
            ],
            "BATCH": ["2", "3", "3", "4"],
        }
    )

    result = select_module_serial_numbers(
        df,
        selection_type="serial_number_range",
        start_suffix=20,
        end_suffix=23,
    )

    assert result == ["20WMOHP1000020", "20WMOHP1000021"]


def test_select_all_modules_uses_standard_sorting():
    df = make_test_data().iloc[[2, 0, 1]]

    result = select_module_serial_numbers(
        df,
        selection_type="all",
    )

    assert result == ["M001", "M002", "M003"]


def test_select_exact_modules_preserves_requested_order():
    result = select_module_serial_numbers(
        make_test_data(),
        selection_type="serial_numbers",
        module_ids=["M003", "M001"],
    )

    assert result == ["M003", "M001"]


def test_select_modules_matching_all_conditions():
    result = select_module_serial_numbers(
        make_test_data(),
        selection_type="conditions",
        conditions=[
            {
                "field": "BATCH",
                "operator": "eq",
                "value": "1",
            },
            {
                "field": "MODULE_LENGTH",
                "operator": "ge",
                "value": 22.32,
            },
        ],
        condition_match="all",
    )

    assert result == ["M002"]


def test_select_modules_matching_any_condition():
    result = select_module_serial_numbers(
        make_test_data(),
        selection_type="conditions",
        conditions=[
            {
                "field": "MODULE_LENGTH",
                "operator": "lt",
                "value": 22.31,
            },
            {
                "field": "MODULE_WIDTH",
                "operator": "gt",
                "value": 40.43,
            },
        ],
        condition_match="any",
    )

    assert result == ["M001", "M003"]


def test_between_condition_is_inclusive():
    result = select_module_serial_numbers(
        make_test_data(),
        selection_type="conditions",
        conditions=[
            {
                "field": "MODULE_LENGTH",
                "operator": "between",
                "value": 22.30,
                "upper_value": 22.32,
            }
        ],
    )

    assert result == ["M001", "M002"]


def test_unknown_selection_field_is_rejected():
    with pytest.raises(ValueError, match="Unknown selection field"):
        select_module_serial_numbers(
            make_test_data(),
            selection_type="conditions",
            conditions=[
                {
                    "field": "UNKNOWN_FIELD",
                    "operator": "eq",
                    "value": 1,
                }
            ],
        )
