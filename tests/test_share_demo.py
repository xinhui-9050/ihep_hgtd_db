from pathlib import Path
import json
import os
import subprocess
import sys
import zipfile

import pytest
from streamlit.testing.v1 import AppTest

from metrology.import_store import confirmed_module_data, empty_module_data, import_records, load_store
from metrology.txt_import import preview_txt_files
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


def test_read_only_demo_renders_filters_details_plots_and_never_calls_editors(demo_bundle, monkeypatch):
    destination, _, store_path = demo_bundle
    before = store_path.read_bytes()
    snapshot_path = destination / "sharing/modules.json"
    snapshot_before = snapshot_path.read_bytes()

    def unexpected(*args, **kwargs):
        raise AssertionError("The shared viewer must not invoke DB maintenance")

    monkeypatch.setattr("db_ui.render_db_actions", unexpected)
    monkeypatch.setattr("db_ui.render_inline_module_editor", unexpected)
    monkeypatch.setattr("metrology.import_store._write_store", unexpected)
    app = AppTest.from_file(str(destination / "streamlit_app.py")).run(timeout=30)
    assert not app.exception
    assert [button.label for button in app.sidebar.button] == ["Overview", "Module Info"]
    assert len(app.image) == 4
    assert not app.multiselect
    # Leftover maintenance state cannot enable editing in the viewer.
    app.session_state["module_edit"] = {"sn": "20WMOHT1000001"}
    app.session_state["db_action"] = "import"
    app.session_state["txt_preview"] = []
    next(button for button in app.button if button.label == "Module Info").click().run(timeout=30)
    assert not app.exception
    assert "module_edit" not in app.session_state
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
    assert not any(button.label in {"Edit info", "Import TXT", "Export"} for button in app.button)
    for plot in ["Histograms", "ASIC MF Edge"]:
        app.radio[0].set_value(plot).run(timeout=30)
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
