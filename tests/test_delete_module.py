from copy import deepcopy

import pytest

from metrology.import_store import (
    confirmed_module_data, delete_imported_module, delete_imported_modules, empty_module_data,
    import_records, load_store, save_module_details,
)
from metrology.txt_import import preview_txt_files
from tests.test_txt_import import sample_txt


@pytest.fixture
def imported(tmp_path):
    path = tmp_path / "modules.json"
    source = tmp_path / "T1000001.TXT"
    source.write_text(sample_txt())
    records, errors = preview_txt_files([(source.name, source.read_bytes()),
                                         ("T1000002.TXT", source.read_bytes())])
    assert not errors
    import_records(path, records, empty_module_data(), expected_revision=0)
    return path, source, records


def test_delete_archives_only_target_and_keeps_source_and_other_modules(imported):
    path, source, records = imported
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    original = load_store(path)
    tree = deepcopy(original["modules"][sn]["parttree"])
    tree[0]["child_serial_number"] = "HYBRID-SAVED"
    save_module_details(path, sn, empty_module_data(), {"BATCH": "MANUAL", "GLUE_WB": True},
                        tree, expected_revision=1)
    before = load_store(path)
    source_bytes = source.read_bytes()
    delete_imported_module(path, sn, confirmed_sn=sn, expected_revision=2)
    after = load_store(path)
    assert after["revision"] == 3
    assert after["modules"] == {key: value for key, value in before["modules"].items() if key != sn}
    assert confirmed_module_data(after)["SERIAL_NUMBER"].tolist() == [records[1]["measurements"]["SERIAL_NUMBER"]]
    archived = after["deleted_modules"][0]
    assert archived["serial_number"] == sn and archived["source_revision"] == 2
    assert archived["deleted_at"]
    assert archived["record"] == before["modules"][sn]  # Includes manual fields and parttree for recovery.
    assert source.read_bytes() == source_bytes
    # Reimport is explicit and does not erase the deleted-record archive.
    import_records(path, [records[0]], empty_module_data(), expected_revision=3)
    assert sn in load_store(path)["modules"]
    assert load_store(path)["deleted_modules"] == after["deleted_modules"]


@pytest.mark.parametrize("confirmation", ["", "T1000001", "20WMOHT1000002"])
def test_delete_rejects_wrong_confirmation_without_writing(imported, confirmation):
    path, _, _ = imported
    before = path.read_bytes()
    with pytest.raises(ValueError, match="exact module SN"):
        delete_imported_module(path, "20WMOHT1000001", confirmed_sn=confirmation, expected_revision=1)
    assert path.read_bytes() == before


def test_delete_rejects_unknown_stale_and_unconfirmed_targets(imported, monkeypatch):
    path, _, _ = imported
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Unknown confirmed"):
        delete_imported_module(path, "missing", confirmed_sn="missing", expected_revision=1)
    with pytest.raises(ValueError, match="Data changed"):
        delete_imported_module(path, "20WMOHT1000001", confirmed_sn="20WMOHT1000001", expected_revision=0)
    assert path.read_bytes() == before
    unconfirmed = load_store(path)
    unconfirmed["modules"]["20WMOHT1000001"]["source"] = None
    monkeypatch.setattr("metrology.import_store.load_store", lambda _: deepcopy(unconfirmed))
    with pytest.raises(ValueError, match="Unknown confirmed"):
        delete_imported_module(path, "20WMOHT1000001", confirmed_sn="20WMOHT1000001", expected_revision=1)
    assert path.read_bytes() == before


def test_delete_failure_keeps_record_and_cleans_lock(imported, monkeypatch):
    path, _, _ = imported
    before = path.read_bytes()

    def fail(*args):
        raise OSError("simulated write failure")

    monkeypatch.setattr("metrology.import_store.os.replace", fail)
    with pytest.raises(OSError, match="simulated write failure"):
        delete_imported_module(path, "20WMOHT1000001", confirmed_sn="20WMOHT1000001", expected_revision=1)
    assert path.read_bytes() == before
    assert not path.with_suffix(".json.lock").exists()
    assert not list(path.parent.glob(".modules-*"))


def test_delete_last_module_leaves_valid_empty_db(imported):
    path, _, records = imported
    for revision, record in enumerate(records, 1):
        sn = record["measurements"]["SERIAL_NUMBER"]
        delete_imported_module(path, sn, confirmed_sn=sn, expected_revision=revision)
    after = load_store(path)
    assert confirmed_module_data(after).empty
    assert len(after["deleted_modules"]) == 2


def test_batch_delete_archives_all_in_one_revision(imported):
    path, source, _ = imported
    before = load_store(path)
    source_bytes = source.read_bytes()
    sns = list(before["modules"])
    delete_imported_modules(path, sns, confirmed_sns=sns, expected_revision=1)
    after = load_store(path)
    assert after["revision"] == 2 and confirmed_module_data(after).empty
    assert {entry["serial_number"]: entry["record"] for entry in after["deleted_modules"]} == before["modules"]
    assert {entry["source_revision"] for entry in after["deleted_modules"]} == {1}
    assert len({entry["deleted_at"] for entry in after["deleted_modules"]}) == 1
    assert source.read_bytes() == source_bytes


@pytest.mark.parametrize("sns,confirmed,revision", [
    ([], [], 1),
    (["20WMOHT1000001"] * 2, ["20WMOHT1000001"] * 2, 1),
    (["20WMOHT1000001", ""], ["20WMOHT1000001", ""], 1),
    (["20WMOHT1000001", None], ["20WMOHT1000001", None], 1),
    (["20WMOHT1000001", "missing"], ["20WMOHT1000001", "missing"], 1),
    (["20WMOHT1000001", "20WMOHT1000002"], ["20WMOHT1000001"], 1),
    (["20WMOHT1000001", "20WMOHT1000002"], ["20WMOHT1000001", "20WMOHT1000002"], 0),
])
def test_batch_delete_invalid_targets_confirmation_or_revision_never_write(imported, sns, confirmed, revision):
    path, _, _ = imported
    before = path.read_bytes()
    with pytest.raises(ValueError):
        delete_imported_modules(path, sns, confirmed_sns=confirmed, expected_revision=revision)
    assert path.read_bytes() == before


def test_batch_delete_write_failure_is_atomic(imported, monkeypatch):
    path, _, _ = imported
    before = path.read_bytes()
    sns = list(load_store(path)["modules"])

    def fail(*args):
        raise OSError("simulated batch failure")

    monkeypatch.setattr("metrology.import_store.os.replace", fail)
    with pytest.raises(OSError, match="simulated batch failure"):
        delete_imported_modules(path, sns, confirmed_sns=sns, expected_revision=1)
    assert path.read_bytes() == before
    assert not path.with_suffix(".json.lock").exists()
    assert not list(path.parent.glob(".modules-*"))
