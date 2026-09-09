from copy import deepcopy
from decimal import Decimal

import pandas as pd
import pytest

from metrology.loading import build_module_detail_checks, classify_module_loading_status
from metrology.data_loader import load_data
from metrology.specifications import load_loading_specs
from metrology.txt_import import convert_txt
from tests.test_txt_import import sample_txt
from ui_tables import module_detail_table, styled_module_detail_table


@pytest.mark.parametrize("value,expected", [(2.0, True), (2.4, True), (1.99, False), (2.41, False), (None, None), (float("nan"), None)])
def test_raw_edge_and_alias_checks_share_mean_spec(value, expected):
    values = {f"ASIC_MF_EDGE_{point}_{side}": value for side in ("HV", "LV") for point in ("OUTER", "CENTER")}
    checks = build_module_detail_checks(values, {}, load_loading_specs()["loading"])
    for side in ("HV", "LV"):
        for point in ("OUTER", "CENTER"):
            check = checks[f"ASIC_MF_EDGE_{point}_{side}"]
            assert check == checks[f"{side}_{point}"]
            assert (check["MIN"], check["MAX"], check["PASS"]) == (2.0, 2.4, expected)
    assert "HV_DIFFERENCE" not in checks


@pytest.mark.parametrize("value,expected", [(50, True), (200, True), (49, False), (201, False), (None, None)])
def test_sensor_gap_checks_are_in_um(value, expected):
    values = {"GAP_SENSORS_WB_SIDE": value, "GAP_SENSORS_CONNECTOR_SIDE": value}
    checks = build_module_detail_checks(values, {}, load_loading_specs()["loading"])
    for field in values:
        assert (checks[field]["MIN"], checks[field]["MAX"], checks[field]["PASS"]) == (50, 200, expected)


def test_invalid_measurement_is_not_silently_marked_pass():
    with pytest.raises(ValueError):
        build_module_detail_checks({"ASIC_MF_EDGE_OUTER_HV": "invalid"}, {}, load_loading_specs()["loading"])


def test_detail_checks_follow_config_boundaries_and_visibility():
    specs = load_loading_specs()["loading"]
    specs["asic_mf_edge_mean"].update(minimum=1, maximum=3, minimum_inclusive=False, maximum_inclusive=False, enabled=False, visible=False)
    values = {"ASIC_MF_EDGE_OUTER_HV": 1, "HV_OUTER": 1}
    checks = build_module_detail_checks(values, {}, specs)
    assert checks["ASIC_MF_EDGE_OUTER_HV"]["PASS"] is False
    assert checks["HV_OUTER"]["ENABLED"] is False
    table = module_detail_table(values, checks)
    assert "HV_OUTER" not in table.index and "ASIC_MF_EDGE_OUTER_HV" not in table.index
    specs["asic_mf_edge_mean"]["visible"] = True
    checks = build_module_detail_checks(values, {}, specs)
    styled = styled_module_detail_table(values, checks)
    assert styled.data.set_index("FIELD").loc["HV_OUTER", "PASS"] == "SKIPPED"
    styled._compute()
    row = styled.data["FIELD"].tolist().index("HV_OUTER")
    assert styled.ctx[(row, 0)] == [("color", "#808080")]


def test_supplemental_failures_do_not_change_aggregate_results():
    df = load_data("data/data.csv").head(1).copy()
    df.loc[:, "ASIC_MF_EDGE_OUTER_HV"] = 1.9
    df.loc[:, "ASIC_MF_EDGE_CENTER_HV"] = 2.5
    result = next(iter(classify_module_loading_status(df).values()))
    original = deepcopy(result)
    checks = build_module_detail_checks(df.iloc[0].to_dict(), result["CHECKS"], load_loading_specs()["loading"])
    assert checks["HV_MEAN"]["PASS"] is True
    assert checks["HV_OUTER"]["PASS"] is False
    assert checks["HV_CENTER"]["PASS"] is False
    assert result == original
    assert checks["HV_MEAN"] == result["CHECKS"]["HV_MEAN"]


def test_imported_asic_gap_is_visible_next_to_dimensions_without_enabling_it():
    values = convert_txt(sample_txt(), "P1000034.TXT")
    assert Decimal(values["ASIC_GAP"]) == Decimal("463.72000")
    checks = {"ASIC_GAP": {"VALUE": float(values["ASIC_GAP"]), "MIN": 290, "MAX": 440,
                            "ENABLED": False, "VISIBLE": True, "PASS": False}}
    table = module_detail_table(values, checks)
    assert table.index[table.index.get_loc("MODULE_LENGTH") + 1] == "ASIC_GAP"
    assert float(table.loc["ASIC_GAP", "VALUE"]) == 463.72
    assert table.loc["ASIC_GAP", "PASS"] == "SKIPPED"
    checks["ASIC_GAP"]["VALUE"] = None
    assert pd.isna(module_detail_table(values, checks).loc["ASIC_GAP", "VALUE"])
    checks["ASIC_GAP"]["VISIBLE"] = False
    assert "ASIC_GAP" not in module_detail_table(values, checks).index


def test_detail_layout_is_stable_for_template_ordered_records():
    values = {"GLUE_WB": False, "MODULE_LENGTH": 22.3, "SERIAL_NUMBER": "TEST",
              "ASIC_GAP": 400, "MODULE_WIDTH": 40.4, "BATCH": "T1"}
    checks = {
        "GLUE_WB": {"VALUE": False, "PASS": True},
        "MODULE_WIDTH": {"VALUE": 40.4, "MIN": 40.28, "MAX": 40.53, "PASS": True},
    }
    table = module_detail_table(values, checks)
    assert table.index[:5].tolist() == ["SERIAL_NUMBER", "BATCH", "MODULE_WIDTH", "MODULE_LENGTH", "ASIC_GAP"]
    assert table.columns.tolist() == ["VALUE", "MIN", "MAX", "PASS"]
