import csv
import io
import json
from copy import deepcopy

import pandas as pd
import pytest

from metrology import workspace as ws
from metrology.import_store import default_parttree, empty_module_data, load_store
from metrology.txt_import import preview_txt_files, template_fields
from tests.test_txt_import import sample_txt


SN1 = "20WMOHT1000001"
SN2 = "20WMOHP1000037"


def csv_bytes(fields, rows, *, bom=False, newline="\r\n"):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator=newline)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig" if bom else "utf-8")


def incoming(filename="T1000001.TXT"):
    records, errors = preview_txt_files([(filename, sample_txt().encode())])
    assert not errors
    return records


def row(sn, **changes):
    record = incoming()[0]["measurements"]
    record.update(SERIAL_NUMBER=sn, BATCH="007", GLUE_WEIGHT="", **changes)
    return record


@pytest.fixture
def workspace(tmp_path):
    data = tmp_path / "data" / "data.csv"
    path = tmp_path / "data" / "imported" / "modules.json"
    tree = data.parent / "parttree.csv"
    path.parent.mkdir(parents=True)
    rows = [row(SN1, MODULE_WIDTH="40.4158600", MODULE_WEIGHT="3988.000", NOTE="keep, verbatim"),
            row(SN2, MODULE_WIDTH="40.440660", MODULE_WEIGHT="3718.300", NOTE="")]
    fields = list(rows[0])
    data.write_bytes(csv_bytes(fields, rows, bom=True))
    stale = deepcopy(rows[0])
    stale["MODULE_WIDTH"] = "99"
    path.write_text(json.dumps({"schema_version": 1, "revision": 4, "modules": {
        SN1: {"measurements": stale, "parttree": default_parttree(SN1),
              "source": {"filename": "T1000001.TXT", "sha256": "original", "imported_at": "old"}},
    }, "deleted_modules": []}), encoding="utf-8")
    return path, data, tree


def read_rows(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))


def snapshot(paths):
    return [path.read_bytes() if path.exists() else None for path in paths]


def test_csv_is_authority_and_direct_edits_are_seen_on_reload(workspace):
    path, data, _ = workspace
    original = data.read_bytes()
    store = ws.load_workspace(path)
    assert list(store["modules"]) == [SN1, SN2]
    assert store["modules"][SN1]["measurements"]["MODULE_WIDTH"] == "40.4158600"
    assert store["modules"][SN2]["source"] is None
    assert store["modules"][SN1]["source"]["sha256"] == "original"
    assert store["modules"][SN1]["parttree"] == default_parttree(SN1)
    df = ws.workspace_data(store).set_index("SERIAL_NUMBER")
    assert df.loc[SN1, "BATCH"] == "007"
    assert not bool(df.loc[SN1, "GLUE_WB"])
    assert pd.isna(df.loc[SN1, "GLUE_WEIGHT"])
    assert store["modules"][SN1]["measurements"]["GLUE_WB"] == ""
    assert data.read_bytes() == original
    data.write_bytes(original.replace(b"40.4158600", b"40.5123400"))
    assert ws.workspace_data(ws.load_workspace(path)).iloc[0]["MODULE_WIDTH"] == pytest.approx(40.51234)


@pytest.mark.parametrize("marker", ["NaN", "NA", "N/A"])
def test_csv_missing_tokens_survive_metadata_save_and_other_txt_import(workspace, marker):
    path, data, _ = workspace
    rows = read_rows(data)
    rows[0]["GAP_SENSORS_CONNECTOR_SIDE"] = marker
    rows[0]["GLUE_WB"] = marker
    data.write_bytes(csv_bytes(list(rows[0]), rows, bom=True))
    store = ws.load_workspace(path)
    df = ws.workspace_data(store).set_index("SERIAL_NUMBER")
    assert pd.isna(df.loc[SN1, "GAP_SENSORS_CONNECTOR_SIDE"])
    assert not bool(df.loc[SN1, "GLUE_WB"])
    assert store["modules"][SN1]["measurements"]["GAP_SENSORS_CONNECTOR_SIDE"] == marker
    ws.save_module_details(path, SN2, empty_module_data(), {"BATCH": "8"}, [],
                           expected_revision=4, workspace=store)
    assert read_rows(data)[0] == rows[0]
    updated = ws.load_workspace(path)
    ws.import_records(path, incoming("P1000037.TXT"), empty_module_data(), overwrite=True,
                      expected_revision=5, workspace=updated)
    assert read_rows(data)[0] == rows[0]
    updated = ws.load_workspace(path)
    ws.save_module_details(path, SN1, empty_module_data(), {"BATCH": "9"},
                           updated["modules"][SN1]["parttree"], expected_revision=6, workspace=updated)
    assert read_rows(data)[0]["GAP_SENSORS_CONNECTOR_SIDE"] == marker
    assert read_rows(data)[0]["MODULE_WIDTH"] == "40.4158600"


def test_missing_csv_does_not_resurrect_json_rows(workspace):
    path, data, _ = workspace
    data.unlink()
    assert ws.workspace_data(ws.load_workspace(path)).empty
    assert len(load_store(path)["modules"]) == 1


@pytest.mark.parametrize("serial", [SN1, "", "NA"])
def test_duplicate_or_missing_csv_identifiers_are_rejected(workspace, serial):
    path, data, _ = workspace
    rows = read_rows(data)
    rows[1]["SERIAL_NUMBER"] = serial
    data.write_bytes(csv_bytes(list(rows[0]), rows))
    before = snapshot(workspace)
    with pytest.raises(ValueError, match="unique, nonempty SERIAL_NUMBER"):
        ws.load_workspace(path)
    assert snapshot(workspace) == before


def test_existing_parttree_csv_is_authoritative_and_preserves_drafts(workspace):
    path, _, tree = workspace
    relationships = default_parttree(SN2)
    relationships[0]["child_serial_number"] = "HYBRID"
    relationships.append(dict(zip(template_fields("parttree.csv"),
                                  ["Hybrid", "HYBRID", "ASIC", "ASIC-1", ""])))
    tree.write_bytes(csv_bytes(template_fields("parttree.csv"), relationships))
    store = ws.load_workspace(path)
    assert store["modules"][SN1]["parttree"] == []
    assert store["modules"][SN2]["parttree"] == relationships
    tree.write_bytes(csv_bytes(template_fields("parttree.csv"), []))
    assert not any(record["parttree"] for record in ws.load_workspace(path)["modules"].values())


def test_save_csv_only_record_preserves_precision_extra_columns_and_parts(workspace):
    path, data, tree = workspace
    store = ws.load_workspace(path)
    original_first = read_rows(data)[0]
    relationships = default_parttree(SN2)
    relationships[0]["child_serial_number"] = "NEW-HV"
    ws.save_module_details(path, SN2, empty_module_data(),
                           {"BATCH": "8", "MODULE_WEIGHT": "3718.3", "GLUE_WEIGHT": "14.40"},
                           relationships, expected_revision=4, workspace=store["_workspace"])
    updated = ws.load_workspace(path)
    assert updated["revision"] == 5
    assert read_rows(data)[0] == original_first
    assert updated["modules"][SN2]["measurements"]["MODULE_WIDTH"] == "40.440660"
    assert updated["modules"][SN2]["measurements"]["GLUE_WEIGHT"] == "14.40"
    assert updated["modules"][SN2]["source"] is None
    assert updated["modules"][SN2]["parttree"] == relationships
    assert tree.exists() and data.read_bytes().startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in data.read_bytes()
    assert "_workspace" not in load_store(path)


def test_txt_confirm_writes_csv_and_preserves_manual_fields_and_parts(workspace):
    path, data, _ = workspace
    store = ws.load_workspace(path)
    records = incoming()
    records[0]["measurements"]["MODULE_WIDTH"] = "40.50000"
    records[0]["batch"] = ""
    source_tree = deepcopy(store["modules"][SN1]["parttree"])
    ws.import_records(path, records, empty_module_data(), overwrite=True,
                      expected_revision=4, workspace=store)
    result = ws.load_workspace(path)
    values = result["modules"][SN1]["measurements"]
    assert values["MODULE_WIDTH"] == "40.50000"
    assert values["MODULE_WEIGHT"] == "3988.000" and values["BATCH"] == "007"
    assert values["NOTE"] == "keep, verbatim"
    assert result["modules"][SN1]["parttree"] == source_tree
    assert result["modules"][SN1]["source"]["filename"] == "T1000001.TXT"
    assert len(read_rows(data)) == 2
    more = incoming("T1000002.TXT")
    more[0]["batch"] = "9"
    ws.import_records(path, more, empty_module_data(), expected_revision=5, workspace=result)
    assert len(read_rows(data)) == 3
    assert ws.workspace_data(ws.load_workspace(path)).iloc[-1]["BATCH"] == "9"


def test_assembly_date_save_and_blank_clear_roundtrip(workspace):
    path, data, _ = workspace
    store = ws.load_workspace(path)
    tree = store["modules"][SN2]["parttree"]
    ws.save_module_details(path, SN2, empty_module_data(), {"ASSEMBLY_DATE": "2026-11-18"},
                           tree, expected_revision=4, workspace=store)
    updated = ws.load_workspace(path)
    assert updated["modules"][SN2]["measurements"]["ASSEMBLY_DATE"] == "2026-11-18"
    assert read_rows(data)[1]["ASSEMBLY_DATE"] == "2026-11-18"
    assert ws.workspace_data(updated).set_index("SERIAL_NUMBER").loc[SN2, "ASSEMBLY_DATE"] == "2026-11-18"
    ws.save_module_details(path, SN2, empty_module_data(), {"ASSEMBLY_DATE": ""},
                           tree, expected_revision=5, workspace=updated)
    cleared = ws.load_workspace(path)
    assert read_rows(data)[1]["ASSEMBLY_DATE"] == ""
    assert pd.isna(ws.workspace_data(cleared).set_index("SERIAL_NUMBER").loc[SN2, "ASSEMBLY_DATE"])
    assert cleared["revision"] == 6


@pytest.mark.parametrize("date", ["2026/11/18", "2025-02-29", "2026-11-18T12:00:00"])
def test_invalid_assembly_date_save_leaves_all_workspace_files_unchanged(workspace, date):
    path, _, _ = workspace
    store = ws.load_workspace(path)
    before = snapshot(workspace)
    with pytest.raises(ValueError, match="ASSEMBLY_DATE"):
        ws.save_module_details(path, SN2, empty_module_data(), {"ASSEMBLY_DATE": date},
                               store["modules"][SN2]["parttree"], expected_revision=4, workspace=store)
    assert snapshot(workspace) == before
    assert not path.with_suffix(".json.lock").exists()


def test_txt_reimport_preserves_assembly_date_and_new_import_leaves_it_missing(workspace):
    path, data, _ = workspace
    store = ws.load_workspace(path)
    ws.save_module_details(path, SN1, empty_module_data(), {"ASSEMBLY_DATE": "2024-02-29"},
                           store["modules"][SN1]["parttree"], expected_revision=4, workspace=store)
    updated = ws.load_workspace(path)
    records = incoming()
    records[0]["measurements"]["MODULE_WIDTH"] = "40.50000"
    ws.import_records(path, records, empty_module_data(), overwrite=True,
                      expected_revision=5, workspace=updated)
    reimported = ws.load_workspace(path)
    assert reimported["modules"][SN1]["measurements"]["ASSEMBLY_DATE"] == "2024-02-29"
    assert reimported["modules"][SN1]["measurements"]["MODULE_WIDTH"] == "40.50000"
    ws.import_records(path, incoming("T1000002.TXT"), empty_module_data(),
                      expected_revision=6, workspace=reimported)
    result = ws.load_workspace(path)
    new_sn = "20WMOHT1000002"
    assert result["modules"][new_sn]["source"]["imported_at"]
    assert pd.isna(ws.workspace_data(result).set_index("SERIAL_NUMBER").loc[new_sn, "ASSEMBLY_DATE"])
    assert read_rows(data)[-1]["ASSEMBLY_DATE"] == ""
    assert read_rows(data)[0]["ASSEMBLY_DATE"] == "2024-02-29"


@pytest.mark.parametrize("changed", ["data", "parttree", "store"])
def test_stale_external_files_reject_form_save_without_writing(workspace, changed):
    path, data, tree = workspace
    store = ws.load_workspace(path)
    target = {"data": data, "parttree": tree, "store": path}[changed]
    if changed == "data":
        target.write_bytes(target.read_bytes().replace(b"40.4158600", b"40.5000000"))
    elif changed == "parttree":
        target.write_bytes(csv_bytes(template_fields("parttree.csv"), []))
    else:
        target.write_text(target.read_text().replace('"revision": 4', '"revision": 5'))
    before = snapshot(workspace)
    with pytest.raises(ValueError, match="changed"):
        ws.save_module_details(path, SN2, empty_module_data(), {"BATCH": "9"}, [],
                               expected_revision=4, workspace=store)
    assert snapshot(workspace) == before
    assert not path.with_suffix(".json.lock").exists()


def test_stale_revision_rejected_even_with_current_file_snapshot(workspace):
    path, _, _ = workspace
    store = ws.load_workspace(path)
    before = snapshot(workspace)
    with pytest.raises(ValueError, match="changed"):
        ws.sync_workspace(path, expected_revision=3, workspace=store)
    assert snapshot(workspace) == before


def test_delete_csv_only_and_txt_records_archives_full_records(workspace):
    path, data, tree = workspace
    store = ws.load_workspace(path)
    before = deepcopy(store["modules"])
    ws.delete_imported_modules(path, [SN1, SN2], confirmed_sns=[SN1, SN2],
                               expected_revision=4, workspace=store)
    result = ws.load_workspace(path)
    assert result["revision"] == 5 and not result["modules"]
    assert read_rows(data) == [] and read_rows(tree) == []
    assert {entry["serial_number"]: entry["record"] for entry in result["deleted_modules"]} == before


@pytest.mark.parametrize("stage", ["parttree", "store"])
def test_multifile_failure_rolls_back_all_files(workspace, monkeypatch, stage):
    path, data, tree = workspace
    store = ws.load_workspace(path)
    before = snapshot(workspace)
    original_replace = ws.os.replace
    destination = {"parttree": tree, "store": path}[stage]
    failed = False

    def fail_once(source, target):
        nonlocal failed
        if str(target) == str(destination) and not failed:
            failed = True
            raise OSError("simulated transaction failure")
        return original_replace(source, target)

    monkeypatch.setattr(ws.os, "replace", fail_once)
    with pytest.raises(OSError, match="simulated transaction failure"):
        ws.sync_workspace(path, expected_revision=4, workspace=store)
    assert snapshot(workspace) == before
    assert not path.with_suffix(".json.lock").exists()
    assert not list(data.parent.rglob(".workspace-*"))


def test_parttree_import_merges_selected_roots_and_requires_replacement_choice(workspace):
    path, _, _ = workspace
    store = ws.load_workspace(path)
    fields = template_fields("parttree.csv")
    relationships = [dict(zip(fields, values)) for values in [
        ["Hybrid", "HYBRID-NEW", "Sensor", "SENSOR-NEW", "top"],
        ["Module", SN2, "Hybrid", "HYBRID-NEW", "HV"],
        ["Module", SN2, "Module_flex", "", ""],
    ]]
    content = csv_bytes(fields, relationships)
    assert ws.import_parttree(path, content, expected_revision=4, workspace=store) == [SN2]
    updated = ws.load_workspace(path)
    assert updated["modules"][SN1]["parttree"] == store["modules"][SN1]["parttree"]
    assert updated["modules"][SN2]["parttree"] == relationships
    before = snapshot(workspace)
    with pytest.raises(ValueError, match="confirm replacement"):
        ws.import_parttree(path, content, expected_revision=5, workspace=updated)
    assert snapshot(workspace) == before
    ws.import_parttree(path, content, expected_revision=5, workspace=updated, overwrite=True)
    assert ws.load_workspace(path)["revision"] == 6


@pytest.mark.parametrize("relations,match", [
    ([(SN2, "H"), (SN2, "H")], "Duplicate"),
    ([(SN2, "H"), (SN1, "H")], "Duplicate"),
    ([(SN2, SN2)], "cycle"),
    ([("A", "B"), ("B", "A")], "cycle"),
    ([("unknown", "H")], "Orphan"),
    ([("", "H")], "Orphan"),
])
def test_invalid_parttree_cannot_change_any_file(workspace, relations, match):
    path, _, _ = workspace
    store = ws.load_workspace(path)
    fields = template_fields("parttree.csv")
    rows = [dict(zip(fields, ["Module", parent, "Hybrid", child, ""])) for parent, child in relations]
    before = snapshot(workspace)
    with pytest.raises(ValueError, match=match):
        ws.import_parttree(path, csv_bytes(fields, rows), expected_revision=4, workspace=store)
    assert snapshot(workspace) == before


def test_explicit_paths_and_missing_store_bootstrap_from_csv(workspace, tmp_path):
    _, data, _ = workspace
    path = tmp_path / "custom" / "store.json"
    tree = tmp_path / "custom" / "relationships.csv"
    store = ws.load_workspace(path, data_path=data, parttree_path=tree)
    assert store["revision"] == 0
    ws.sync_workspace(path, expected_revision=0, workspace=store)
    assert path.exists() and tree.exists()
    assert len(ws.load_workspace(path, data, tree)["modules"]) == 2


def test_missing_workspace_keeps_legacy_api_compatible(tmp_path):
    path = tmp_path / "modules.json"
    ws.import_records(path, incoming(), empty_module_data(), expected_revision=0)
    assert list(load_store(path)["modules"]) == [SN1]
    assert not (tmp_path / "data.csv").exists()
