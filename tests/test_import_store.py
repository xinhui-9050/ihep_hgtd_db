import csv
import io

import pandas as pd
import pytest

from metrology.data_loader import normalize_data
from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.import_store import (
    default_parttree, export_module_qf, export_parttree, import_records,
    load_store, merged_data, save_module_details,
)
from metrology.loading import classify_module_loading_status
from metrology.txt_import import convert_txt, preview_txt_files, template_fields
from tests.test_txt_import import sample_txt


SN = "20WMOHP1000034"


@pytest.fixture
def base():
    row = convert_txt(sample_txt(), "P1000033.TXT")
    row["BATCH"] = "old"
    return normalize_data(pd.DataFrame([row]))


def incoming(filename="P1000034.TXT"):
    return preview_txt_files([(filename, sample_txt().encode())])[0]


def csv_rows(content):
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


def test_import_roundtrip_classification_and_template_exports(tmp_path, base):
    path = tmp_path / "modules.json"
    import_records(path, incoming(), base, expected_revision=0)
    store = load_store(path)
    df = merged_data(base, store)
    assert len(df) == 2
    assert store["revision"] == 1
    assert df.loc[df.SERIAL_NUMBER == SN, "ASIC_GAP"].iloc[0] == pytest.approx(463.72)
    assert not bool(df.loc[df.SERIAL_NUMBER == SN, "GLUE_WB"].iloc[0])
    assert pd.isna(df.loc[df.SERIAL_NUMBER != SN, "GLUE_WB"].iloc[0])  # Legacy CSV stays unchanged.
    statuses = classify_module_loading_status(df)
    assert SN in statuses
    assert statuses[SN]["BATCH"] is None
    metrics = calculate_asic_mf_edge_metrics(df)
    assert metrics[SN]["BATCH"] is None
    metric_rows = pd.DataFrame([{"SERIAL_NUMBER": sn, "BATCH": value["BATCH"],
                                 "HV_MEAN": value["HV"]["MEAN"]}
                                for sn, value in metrics.items()])
    combined = df.merge(metric_rows, on=["SERIAL_NUMBER", "BATCH"])
    assert combined.loc[combined.SERIAL_NUMBER == SN, "HV_MEAN"].iloc[0] == pytest.approx(2.26816)
    exported = csv_rows(export_module_qf(df))
    assert list(exported[0]) == template_fields("module_qf_measurement_template.csv")
    assert "BATCH" not in exported[0] and "ASIC_GAP" not in exported[0]
    assert exported[1]["GLUE_WB"] == "F"
    assert exported[0]["GLUE_WB"] == ""


def test_reimport_preserves_manual_fields_and_arbitrary_parttree(tmp_path, base):
    path = tmp_path / "modules.json"
    import_records(path, incoming(), base, expected_revision=0)
    tree = default_parttree(SN)
    for row, child in zip(tree, ["HV-HYBRID", "LV-HYBRID", "FLEX"]):
        row["child_serial_number"] = child
    tree.append(dict(zip(template_fields("parttree.csv"),
                         ["Hybrid", "HV-HYBRID", "Sensor", "SENSOR-1", "top"])))
    tree.append(dict(zip(template_fields("parttree.csv"),
                         ["Hybrid", "HV-HYBRID", "ASIC", "ASIC-1", "bottom"])))
    save_module_details(path, SN, base, {"GLUE_WB": "F", "MODULE_WEIGHT": "3724.1", "BATCH": "manual"},
                        tree, expected_revision=1)
    changed = incoming()
    changed[0]["measurements"]["MODULE_WIDTH"] = "40.50"
    import_records(path, changed, base, overwrite=True, expected_revision=2)
    store = load_store(path)
    row = store["modules"][SN]["measurements"]
    assert row["MODULE_WIDTH"] == "40.50"
    assert row["GLUE_WB"] == "F"
    assert row["MODULE_WEIGHT"] == "3724.1"
    assert row["BATCH"] == "manual"
    tree_csv, warnings = export_parttree(store, [SN])
    assert not warnings
    assert len(csv_rows(tree_csv)) == 5
    assert csv_rows(tree_csv)[2]["child_kind_of_part"] == "Module_flex"
    exported = csv_rows(export_module_qf(merged_data(base, store)))
    assert exported[1]["GLUE_WB"] == "F"


def test_draft_relationships_not_exported(tmp_path, base):
    path = tmp_path / "modules.json"
    import_records(path, incoming(), base, expected_revision=0)
    output, warnings = export_parttree(load_store(path), [SN])
    assert csv_rows(output) == [] and len(warnings) == 3


def test_unknown_filename_requires_manual_sn(tmp_path, base):
    path = tmp_path / "modules.json"
    records = incoming("unknown.txt")
    with pytest.raises(ValueError, match="Module SN is required"):
        import_records(path, records, base, expected_revision=0)
    assert not path.exists()
    records[0]["measurements"]["SERIAL_NUMBER"] = "MANUAL-SN"
    import_records(path, records, base, expected_revision=0)
    assert "MANUAL-SN" in load_store(path)["modules"]


def test_duplicate_and_existing_modules_require_explicit_choice(tmp_path, base):
    path = tmp_path / "modules.json"
    with pytest.raises(ValueError, match="Multiple TXT"):
        import_records(path, incoming() * 2, base, expected_revision=0)
    with pytest.raises(ValueError, match="already exists"):
        import_records(path, incoming("P1000033.TXT"), base, expected_revision=0)
    assert not path.exists()
    import_records(path, incoming(), base, expected_revision=0)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        import_records(path, incoming(), base, expected_revision=1)
    assert path.read_bytes() == before


def test_invalid_metadata_and_stale_save_are_atomic(tmp_path, base):
    path = tmp_path / "modules.json"
    import_records(path, incoming(), base, expected_revision=0)
    before = path.read_bytes()
    for values in [{"GLUE_WB": "maybe"}, {"MODULE_WEIGHT": "oops"}, {"MODULE_WIDTH": "40"},
                   {"MODULE_WEIGHT": "inf"}, {"PULL_TEST_ASIC_0": "NaN"}]:
        with pytest.raises(ValueError):
            save_module_details(path, SN, base, values, [], expected_revision=1)
    with pytest.raises(ValueError, match="another session"):
        save_module_details(path, SN, base, {}, [], expected_revision=0)
    assert path.read_bytes() == before
    assert not path.with_suffix(".json.lock").exists()


def test_missing_dataframe_identity_is_not_stringified(tmp_path, base):
    records = incoming()
    records[0]["measurements"]["SERIAL_NUMBER"] = pd.NA
    with pytest.raises(ValueError, match="Module SN is required"):
        import_records(tmp_path / "modules.json", records, base, expected_revision=0)


def test_parttree_disconnected_self_parent_and_cycle():
    fields = template_fields("parttree.csv")
    def export(relations):
        tree = [dict(zip(fields, ["Module", parent, "Hybrid", child, ""])) for parent, child in relations]
        return export_parttree({"modules": {SN: {"parttree": tree}}}, [SN])
    output, warnings = export([("OTHER", "CHILD")])
    assert not csv_rows(output) and warnings
    with pytest.raises(ValueError, match="own parent"):
        export([(SN, SN)])
    with pytest.raises(ValueError, match="cycle"):
        export([(SN, "HYBRID"), ("HYBRID", SN)])


def test_corrupt_store_is_not_replaced(tmp_path, base):
    path = tmp_path / "modules.json"
    path.write_text("{broken")
    with pytest.raises(ValueError, match="Cannot read import store"):
        import_records(path, incoming(), base, expected_revision=0)
    assert path.read_text() == "{broken"
