from pathlib import Path
import csv
import json
import os
import subprocess
import sys
import zipfile

import pytest
from streamlit.testing.v1 import AppTest

from metrology.import_store import confirmed_module_data, empty_module_data, import_records, load_store
from metrology.txt_import import preview_txt_files
from metrology.workspace import load_workspace, workspace_data
from tests.test_txt_import import sample_txt
from tooling.build_share_demo import DEPLOY_FILES, ROOT, RUNTIME_FILES, build_share_demo


@pytest.fixture
def demo_bundle(tmp_path):
    store_path = tmp_path / "live.json"
    records, errors = preview_txt_files([("T1000001.TXT", sample_txt().encode()),
                                         ("T1000002.TXT", sample_txt().encode())])
    assert not errors
    records[0]["source"]["relative_path"] = "private-acquisition-folder/T1000001.TXT"
    import_records(store_path, records, empty_module_data(), expected_revision=0)
    # Simulate a previously imported snapshot from before DB defaults existed.
    legacy = load_store(store_path)
    legacy["modules"]["20WMOHT1000002"]["measurements"]["GLUE_WB"] = None
    store_path.write_text(json.dumps(legacy), encoding="utf-8")
    original = store_path.read_bytes()
    destination = tmp_path / "demo"
    archive = build_share_demo(destination, store_path=store_path)
    assert store_path.read_bytes() == original
    return destination, archive, store_path


def test_demo_bundle_has_only_allowlisted_files_and_equal_measurements(demo_bundle):
    destination, archive, store_path = demo_bundle
    with zipfile.ZipFile(archive) as zipped:
        files = {name for name in zipped.namelist() if not name.endswith("/")}
    assert files == set(RUNTIME_FILES) | set(DEPLOY_FILES.values()) | {
        "sharing/modules.json", "sharing/snapshot_info.json",
    }
    snapshot = load_store(destination / "sharing/modules.json")
    source = load_store(store_path)
    assert source["modules"]["20WMOHT1000002"]["measurements"]["GLUE_WB"] is None
    assert snapshot["modules"]["20WMOHT1000002"]["measurements"]["GLUE_WB"] == "False"
    assert confirmed_module_data(snapshot).equals(confirmed_module_data(source))
    assert "private-acquisition-folder" not in (destination / "sharing/modules.json").read_text()
    info = json.loads((destination / "sharing/snapshot_info.json").read_text())
    assert info["source_revision"] == source["revision"]
    assert info["module_count"] == 2 and info["read_only"] is True
    for name in ("loading_specs.json", "spec_column_bindings.json"):
        assert (destination / "config" / name).read_bytes() == (ROOT / "config" / name).read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        build_share_demo(destination, store_path=store_path)


def test_demo_bundle_rejects_empty_store_without_creating_output(tmp_path):
    with pytest.raises(ValueError, match="No confirmed modules"):
        build_share_demo(tmp_path / "demo", store_path=tmp_path / "missing.json")
    assert not (tmp_path / "demo").exists()


@pytest.mark.parametrize("use_default_workspace", [True, False])
def test_workspace_snapshot_uses_current_csv_and_includes_csv_only_modules(
        tmp_path, monkeypatch, use_default_workspace):
    from tooling import build_share_demo as share

    store_path = tmp_path / "data" / "imported" / "modules.json"
    csv_path = tmp_path / "data" / "data.csv"
    tree_path = tmp_path / "data" / "parttree.csv"
    records, errors = preview_txt_files([("T1000001.TXT", sample_txt().encode()),
                                         ("T1000002.TXT", sample_txt().encode())])
    assert not errors
    import_records(store_path, records[:1], empty_module_data(), expected_revision=0)
    rows = [dict(record["measurements"], BATCH="8", GLUE_WEIGHT="9.5",
                 CUSTOM_NOTE=f"CSV note {index}") for index, record in enumerate(records)]
    rows[0]["MODULE_WIDTH"] = "40.49"  # A later external CSV edit must beat the old JSON snapshot.
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    before = {path: path.read_bytes() for path in (csv_path, store_path)}
    expected = workspace_data(load_workspace(store_path, data_path=csv_path,
                                             parttree_path=tree_path))
    if use_default_workspace:
        calls = []

        def load_local_workspace(path, **kwargs):
            calls.append((path, kwargs))
            assert path == ROOT / "data" / "imported" / "modules.json"
            return load_workspace(store_path, data_path=csv_path, parttree_path=tree_path)

        monkeypatch.setattr(share, "load_workspace", load_local_workspace)
        build_share_demo(tmp_path / "demo")
        assert len(calls) == 1
    else:
        build_share_demo(tmp_path / "demo", store_path=store_path,
                         data_path=csv_path, parttree_path=tree_path)
    snapshot_path = tmp_path / "demo" / "sharing" / "modules.json"
    snapshot = load_store(snapshot_path)
    assert confirmed_module_data(snapshot).reindex(columns=expected.columns).equals(expected)
    assert set(snapshot["modules"]) == {"20WMOHT1000001", "20WMOHT1000002"}
    assert snapshot["modules"]["20WMOHT1000001"]["measurements"]["MODULE_WIDTH"] == "40.49"
    assert snapshot["modules"]["20WMOHT1000002"]["measurements"]["CUSTOM_NOTE"] == "CSV note 1"
    source = snapshot["modules"]["20WMOHT1000002"]["source"]
    assert source["kind"] == "csv_snapshot" and source["filename"] == "data.csv"
    assert source["imported_at"]
    assert "_workspace" not in snapshot
    assert {path: path.read_bytes() for path in before} == before
    assert not tree_path.exists()


def test_read_only_demo_renders_filters_details_plots_and_never_calls_editors(demo_bundle, monkeypatch):
    destination, _, store_path = demo_bundle
    before = store_path.read_bytes()
    snapshot_path = destination / "sharing/modules.json"
    snapshot_before = snapshot_path.read_bytes()

    def unexpected(*args, **kwargs):
        raise AssertionError("The shared viewer must not invoke DB maintenance")

    monkeypatch.setattr("frontend.transfers.render_db_actions", unexpected)
    monkeypatch.setattr("frontend.pages.render_inline_module_editor", unexpected)
    monkeypatch.setattr("frontend.pages.render_batch_module_editor", unexpected)
    monkeypatch.setattr("metrology.import_store._write_store", unexpected)
    app = AppTest.from_file(str(destination / "streamlit_app.py")).run(timeout=30)
    assert not app.exception
    assert [button.label for button in app.sidebar.button] == ["Overview", "Module Info"]
    assert len(app.image) == 4
    assert not app.multiselect
    # Leftover maintenance state cannot enable editing in the viewer.
    app.session_state["module_edit"] = {"sn": "20WMOHT1000001"}
    app.session_state["module_delete"] = {"sn": "20WMOHT1000001"}
    app.session_state["module_batch_edit"] = {"sns": ["20WMOHT1000001"]}
    app.session_state["module_batch_delete"] = {"sns": ["20WMOHT1000001"]}
    app.session_state["db_action"] = "import"
    app.session_state["txt_preview"] = []
    next(button for button in app.button if button.label == "Module Info").click().run(timeout=30)
    assert not app.exception
    assert "module_edit" not in app.session_state
    assert "module_delete" not in app.session_state
    assert "module_batch_edit" not in app.session_state
    assert "module_batch_delete" not in app.session_state
    assert "db_action" not in app.session_state
    assert "txt_preview" not in app.session_state
    app.multiselect[0].select("20WMOHT1000001").run(timeout=30)
    app.session_state["module_detail_20WMOHT1000001"] = True
    app.run(timeout=30)
    assert not app.exception
    details = app.expander[0].dataframe[0].value.set_index("FIELD")
    assert details.loc["SERIAL_NUMBER", "VALUE"] == "20WMOHT1000001"
    assert details.loc["MODULE_WIDTH", "VALUE"] != ""
    assert not app.text_input and not app.get("file_uploader") and not app.get("download_button")
    assert not any(button.label in {"Edit info", "Delete module", "Confirm deletion", "Import TXT", "Export"}
                   for button in app.button)
    for plot in ["Histograms", "ASIC MF Edge"]:
        app.radio[0].set_value(plot).run(timeout=30)
        assert not app.exception and len(app.image) == 1
        if plot == "Histograms":
            for group in ["Glue amount", "Module gaps", "Loading glue heights", "Alignment"]:
                next(widget for widget in app.radio if widget.label == "Measurement group").set_value(group).run(timeout=30)
                assert not app.exception and len(app.image) == 1
    filter_button = next(button for button in app.button
                         if button.key and button.key.startswith("filter_") and button.label.endswith("· 1"))
    filter_button.click().run(timeout=30)
    assert not app.exception
    assert store_path.read_bytes() == before
    assert snapshot_path.read_bytes() == snapshot_before


def test_packaged_entrypoint_runs_without_development_repository(demo_bundle):
    destination, _, _ = demo_bundle
    result = subprocess.run(
        [sys.executable, "-c", "from streamlit.testing.v1 import AppTest; "
         "app=AppTest.from_file('streamlit_app.py').run(timeout=30); "
         "assert not app.exception, list(app.exception); "
         "assert len(app.image)==4; print('standalone viewer OK')"],
        cwd=destination, env={**os.environ, "PYTHONPATH": "", "MPLBACKEND": "Agg"},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "standalone viewer OK" in result.stdout


def test_missing_demo_snapshot_does_not_fall_back_to_local_db(demo_bundle):
    destination, _, _ = demo_bundle
    # Remove only the generated test fixture, never the real DB.
    (destination / "sharing/modules.json").unlink()
    app = AppTest.from_file(str(destination / "streamlit_app.py")).run(timeout=30)
    assert not app.exception
    assert any("Demo snapshot is missing" in error.value for error in app.error)
    assert not app.image and not app.button
