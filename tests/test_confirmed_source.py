from copy import deepcopy

import pytest

from metrology.import_store import (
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
