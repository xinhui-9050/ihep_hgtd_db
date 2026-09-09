from copy import deepcopy

import pytest
import pandas as pd

from metrology.import_store import (
    DEFAULT_FALSE_FIELDS, apply_inspection_defaults,
    confirmed_module_data, default_parttree, empty_module_data, import_records,
    load_store, save_module_details,
)
from metrology.txt_import import preview_txt_files
from tests.test_txt_import import sample_txt


def test_empty_and_unconfirmed_records_do_not_populate_ui():
    empty = empty_module_data()
    assert empty.empty
    assert {"SERIAL_NUMBER", "BATCH", "ASIC_GAP", "GLUE_WEIGHT", "MODULE_WIDTH"} <= set(empty.columns)
    records, _ = preview_txt_files([("P1000099.TXT", sample_txt().encode())])
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    store = {"schema_version": 1, "revision": 0, "modules": {sn: {
        "measurements": records[0]["measurements"], "parttree": default_parttree(sn), "source": None,
    }}}
    original = deepcopy(store)
    assert confirmed_module_data(store).empty
    assert store == original  # Legacy metadata drafts are retained, not deleted.


def test_confirmed_txt_roundtrip_preserves_asic_gap_and_manual_information(tmp_path):
    path = tmp_path / "modules.json"
    base = empty_module_data()
    records, errors = preview_txt_files([("P1000099.TXT", sample_txt().encode())])
    assert not errors
    assert confirmed_module_data(load_store(path)).empty
    import_records(path, records, base, expected_revision=0)
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    tree = default_parttree(sn)
    tree[0]["child_serial_number"] = "MANUAL-HYBRID"
    save_module_details(path, sn, base, {"BATCH": "MANUAL-BATCH", "GLUE_WB": False}, tree, expected_revision=1)
    import_records(path, records, base, overwrite=True, expected_revision=2)
    store = load_store(path)
    df = confirmed_module_data(store)
    assert df["SERIAL_NUMBER"].tolist() == [sn]
    assert df.iloc[0]["ASIC_GAP"] == 463.72
    assert df.iloc[0]["BATCH"] == "MANUAL-BATCH"
    assert not df.iloc[0]["GLUE_WB"]
    assert store["modules"][sn]["parttree"][0]["child_serial_number"] == "MANUAL-HYBRID"


def test_duplicate_txt_versions_require_manual_choice_without_writes(tmp_path):
    records, _ = preview_txt_files([(name, sample_txt().encode()) for name in ("P1000099.TXT", "P1000099_1.TXT")])
    path = tmp_path / "modules.json"
    with pytest.raises(ValueError, match="Multiple TXT files target"):
        import_records(path, records, empty_module_data(), expected_revision=0)
    assert not path.exists()


@pytest.mark.parametrize("missing", [None, "", "  ", pd.NA, float("nan")])
def test_inspection_defaults_only_fill_the_four_missing_flags(missing):
    values = {field: missing for field in DEFAULT_FALSE_FIELDS}
    values.update({"WB_FAILED": None, "MODULE_WEIGHT": None, "MODULE_WIDTH": None})
    result = apply_inspection_defaults(values)
    assert all(result[field] == "False" for field in DEFAULT_FALSE_FIELDS)
    assert result["WB_FAILED"] is None and result["MODULE_WIDTH"] is None
    assert result["MODULE_WEIGHT"] is None
    assert values["GLUE_WB"] is missing  # The helper does not mutate its input.
    assert all(apply_inspection_defaults({})[field] == "False" for field in DEFAULT_FALSE_FIELDS)
    for known in [True, False, "True", "False", "T", "F", 0, 1, "invalid"]:
        assert apply_inspection_defaults({"GLUE_WB": known})["GLUE_WB"] == known


def test_legacy_confirmed_flags_default_on_read_without_edit_or_write():
    records, _ = preview_txt_files([("T1000002.TXT", sample_txt().encode())])
    measurements = {**records[0]["measurements"], "BATCH": None}
    sn = measurements["SERIAL_NUMBER"]
    measurements["GLUE_WB"] = "True"
    store = {"schema_version": 1, "revision": 1, "modules": {sn: {
        "measurements": measurements, "parttree": default_parttree(sn),
        "source": {"imported_at": "legacy-import"},
    }}}
    original = deepcopy(store)
    row = confirmed_module_data(store).iloc[0]
    assert bool(row["GLUE_WB"]) is True
    assert all(bool(row[field]) is False for field in DEFAULT_FALSE_FIELDS - {"GLUE_WB"})
    assert pd.isna(row["WB_FAILED"]) and pd.isna(row["MODULE_WEIGHT"])
    assert store == original
    store["modules"][sn]["measurements"]["GLUE_HV"] = "invalid"
    with pytest.raises(ValueError, match="Invalid boolean"):
        confirmed_module_data(store)


def test_import_save_and_reimport_persist_inspection_defaults(tmp_path):
    path = tmp_path / "modules.json"
    records, _ = preview_txt_files([("T1000002.TXT", sample_txt().encode())])
    base = empty_module_data()
    import_records(path, records, base, expected_revision=0)
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    original = load_store(path)["modules"][sn]
    assert all(original["measurements"][field] == "False" for field in DEFAULT_FALSE_FIELDS)
    save_module_details(path, sn, base, {field: True for field in DEFAULT_FALSE_FIELDS},
                        original["parttree"], expected_revision=1)
    import_records(path, records, base, overwrite=True, expected_revision=2)
    row = confirmed_module_data(load_store(path)).iloc[0]
    assert all(bool(row[field]) is True for field in DEFAULT_FALSE_FIELDS)
    save_module_details(path, sn, base, {field: "" for field in DEFAULT_FALSE_FIELDS},
                        original["parttree"], expected_revision=3)
    saved = load_store(path)["modules"][sn]["measurements"]
    assert all(saved[field] == "False" for field in DEFAULT_FALSE_FIELDS)
    assert {key: value for key, value in saved.items() if key not in DEFAULT_FALSE_FIELDS} == {
        key: value for key, value in original["measurements"].items() if key not in DEFAULT_FALSE_FIELDS}
