"""Assembly dates remain optional metadata with one strict calendar format."""
import csv
import io

import pandas as pd
import pytest

from metrology.data_loader import load_data, normalize_data
from metrology.import_store import export_module_qf
from metrology.txt_import import template_fields


def module_frame(**values):
    row = dict.fromkeys(template_fields("module_qf_measurement_template.csv"))
    row.update(SERIAL_NUMBER="20WMOHP1000037", BATCH="8", MODULE_WIDTH="40.44066",
               MODULE_LENGTH="22.29724", **values)
    return pd.DataFrame([row])


def read_frame(frame, reader, tmp_path):
    if reader == "normalize":
        return normalize_data(frame)
    path = tmp_path / "modules.csv"
    frame.to_csv(path, index=False)
    return load_data(path)


@pytest.mark.parametrize("reader", ["normalize", "csv"])
def test_old_data_without_assembly_date_loads_with_missing_string_column(reader, tmp_path):
    original = module_frame()
    assert "ASSEMBLY_DATE" not in original
    result = read_frame(original, reader, tmp_path)
    assert "ASSEMBLY_DATE" in result
    assert str(result["ASSEMBLY_DATE"].dtype) == "string"
    assert pd.isna(result.loc[0, "ASSEMBLY_DATE"])
    assert "ASSEMBLY_DATE" not in original


@pytest.mark.parametrize("reader", ["normalize", "csv"])
@pytest.mark.parametrize("value", ["2026-11-18", "2024-02-29"])
def test_assembly_date_accepts_real_calendar_date_and_leap_day(reader, value, tmp_path):
    result = read_frame(module_frame(ASSEMBLY_DATE=value), reader, tmp_path)
    assert result.loc[0, "ASSEMBLY_DATE"] == value
    assert str(result["ASSEMBLY_DATE"].dtype) == "string"


@pytest.mark.parametrize("reader", ["normalize", "csv"])
@pytest.mark.parametrize("value", [
    "2026/11/18", "2026-1-18", "2026-11-8", "2025-02-29", "1900-02-29",
    "2026-04-31", "2026-13-01", "2026-11-00", "20261118",
    "2026-11-18T00:00:00", "2026-11-18 00:00:00",
])
def test_assembly_date_rejects_wrong_format_and_invalid_calendar_dates(reader, value, tmp_path):
    with pytest.raises(ValueError, match="ASSEMBLY_DATE"):
        read_frame(module_frame(ASSEMBLY_DATE=value), reader, tmp_path)


@pytest.mark.parametrize("reader", ["normalize", "csv"])
@pytest.mark.parametrize("value", [None, pd.NA, "", float("nan")])
def test_assembly_date_missing_values_remain_missing(reader, value, tmp_path):
    result = read_frame(module_frame(ASSEMBLY_DATE=value), reader, tmp_path)
    assert pd.isna(result.loc[0, "ASSEMBLY_DATE"])
    assert str(result["ASSEMBLY_DATE"].dtype) == "string"


@pytest.mark.parametrize("marker", ["NA", "NaN"])
def test_csv_existing_missing_markers_do_not_become_assembly_dates(marker, tmp_path):
    result = read_frame(module_frame(ASSEMBLY_DATE=marker), "csv", tmp_path)
    assert pd.isna(result.loc[0, "ASSEMBLY_DATE"])


def test_standard_module_qf_export_does_not_add_assembly_date():
    frame = normalize_data(module_frame(ASSEMBLY_DATE="2026-11-18"))
    content = export_module_qf(frame).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    expected = template_fields("module_qf_measurement_template.csv")
    assert "ASSEMBLY_DATE" not in expected
    assert reader.fieldnames == expected
    assert next(reader)["SERIAL_NUMBER"] == "20WMOHP1000037"
    assert "2026-11-18" not in content
