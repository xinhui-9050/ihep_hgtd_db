from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


def click(app, label):
    next(button for button in app.button if button.label == label).click()
    app.run(timeout=30)
    assert not app.exception


def test_home_is_data_only_and_does_not_run_llm_or_plots(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("Home must not execute LLM or plot functions")
    monkeypatch.setattr("llm_adapter.tool_router.run_natural_language_request", unexpected)
    for name in ["plot_module_dimensions", "plot_dimension_histograms", "plot_asic_mf_edge_metrics"]:
        monkeypatch.setattr(f"metrology.plotting.{name}", unexpected)
    app = AppTest.from_file("app.py").run(timeout=30)
    assert not app.exception
    assert app.radio[0].value == "Data"
    assert len(app.multiselect) == 1
    assert len(app.text_input) == 0
    assert len(app.tabs) == 0
    assert len(app.get("file_uploader")) == 0
    assert len(app.get("download_button")) == 0
    assert len(app.dataframe) == 2
    assert "LOADING_STATUS" in app.dataframe[0].value.columns
    assert [button.label for button in app.button] == ["Import TXT", "Edit module", "Export"]
    assert app.button[1].disabled and app.button[2].disabled


def test_analysis_is_explicit_and_keeps_statistics_checks_and_plot_choices():
    app = AppTest.from_file("app.py").run(timeout=30)
    app.radio[0].set_value("Analysis").run(timeout=30)
    assert not app.exception
    assert not app.tabs
    assert len(app.info) == 1
    app.multiselect[0].select("20WMOHP1000020").run(timeout=30)
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Statistics", "Loading checks", "Plots"]
    assert [metric.label for metric in app.metric] == ["Selected modules"]
    assert not app.text_input
    for plot_type in ["Histograms", "ASIC MF Edge"]:
        next(widget for widget in app.selectbox if widget.label == "Plot").set_value(plot_type)
        app.run(timeout=30)
        assert not app.exception
        assert len(app.image) == 1
    app.radio[0].set_value("Data").run(timeout=30)
    assert not app.exception
    assert not app.tabs
    assert not app.image


def test_old_trace_and_llm_selection_are_not_shown_or_applied():
    app = AppTest.from_file("app.py").run(timeout=30)
    app.session_state["last_evaluation_trace"] = {"request": "old request"}
    app.session_state["pending_serial_number_selection"] = ["20WMOHP1000020"]
    app.run(timeout=30)
    assert not app.exception
    assert app.multiselect[0].value == []
    assert "Last Evaluation Trace" not in [expander.label for expander in app.expander]
    assert not app.text_input


def test_import_panel_can_be_closed_without_writing():
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Import TXT")
    assert len(app.get("file_uploader")) == 1
    click(app, "Close panel")
    assert not app.get("file_uploader")
    assert "Import confirmed TXT" not in [button.label for button in app.button]


def test_export_warnings_are_summarized_and_only_shown_on_request():
    app = AppTest.from_file("app.py").run(timeout=30)
    app.multiselect[0].select("20WMOHP1000020").run(timeout=30)
    assert not app.warning
    assert not app.get("download_button")
    click(app, "Export")
    assert len(app.warning) == 1
    assert "parttree issues" in app.warning[0].value
    assert len(app.get("download_button")) == 2
    assert "Parttree export details" in [expander.label for expander in app.expander]
    click(app, "Close panel")
    assert not app.warning


def test_db_folder_import_metadata_save_and_reload(tmp_path):
    from metrology.import_store import load_store
    from tests.test_txt_import import sample_txt

    root = Path(__file__).resolve().parents[1]
    input_path = tmp_path / "input"
    input_path.mkdir()
    (input_path / "P1000099.TXT").write_text(sample_txt())
    (input_path / "bad.txt").write_text("WID 40\n")
    store_path = tmp_path / "modules.json"
    code = (root / "app.py").read_text()
    code = code.replace('ROOT = Path(__file__).parent', f'ROOT = Path({str(root)!r})')
    code = code.replace('ROOT / "data" / "imported" / "modules.json"', f'Path({str(store_path)!r})')
    code = code.replace('ROOT / "input"', f'Path({str(input_path)!r})')
    app = AppTest.from_string(code).run(timeout=30)
    assert not store_path.exists()
    click(app, "Import TXT")
    click(app, "Read input/ TXT")
    assert len(app.warning) == 1 and "invalid files" in app.warning[0].value
    click(app, "Import confirmed TXT")
    assert "20WMOHP1000099" in app.multiselect[0].options
    assert load_store(store_path)["revision"] == 1
    assert not app.get("file_uploader")
    app.multiselect[0].select("20WMOHP1000099").run(timeout=30)
    assert not app.exception
    assert not app.text_input
    click(app, "Edit module")
    assert [widget.label for widget in app.text_input] == ["HV Hybrid SN", "LV Hybrid SN", "Flex SN"]
    app.text_input[0].set_value("HV-MANUAL")
    click(app, "Save module metadata")
    assert load_store(store_path)["modules"]["20WMOHP1000099"]["parttree"][0]["child_serial_number"] == "HV-MANUAL"
    assert load_store(store_path)["revision"] == 2
    assert not app.text_input

    click(app, "Edit module")
    app.session_state["parttree_20WMOHP1000099_2"] = {
        "edited_rows": {},
        "added_rows": [{
            "parent_kind_of_part": "Hybrid", "parent_serial_number": "HV-MANUAL",
            "child_kind_of_part": "Sensor", "child_serial_number": "SENSOR-1", "position": "top",
        }],
        "deleted_rows": [],
    }
    click(app, "Save parttree")
    tree = load_store(store_path)["modules"]["20WMOHP1000099"]["parttree"]
    assert tree[-1]["child_serial_number"] == "SENSOR-1"
    click(app, "Edit module")
    app.text_input[2].set_value("FLEX-MANUAL")
    click(app, "Save module metadata")
    tree = load_store(store_path)["modules"]["20WMOHP1000099"]["parttree"]
    assert tree[-1]["child_serial_number"] == "SENSOR-1"
    assert tree[2]["child_serial_number"] == "FLEX-MANUAL"

    restarted = AppTest.from_string(code).run(timeout=30)
    assert not restarted.exception
    assert "20WMOHP1000099" in restarted.multiselect[0].options


def test_compact_component_editor_preserves_custom_and_ambiguous_rows():
    from db_ui import component_bindings, update_component_inputs
    from metrology.import_store import default_parttree

    sn = "MODULE-1"
    tree = default_parttree(sn)
    tree[0]["child_serial_number"] = "HV-1"
    tree.append({
        "parent_kind_of_part": "Hybrid", "parent_serial_number": "HV-1",
        "child_kind_of_part": "ASIC", "child_serial_number": "ASIC-1", "position": "",
    })
    values = {"HV Hybrid SN": "HV-1", "LV Hybrid SN": "LV-1", "Flex SN": "FLEX-1"}
    updated = update_component_inputs(tree, sn, component_bindings(tree, sn), values)
    assert updated[-1] == tree[-1]
    assert tree[1]["child_serial_number"] == ""
    assert updated[1]["child_serial_number"] == "LV-1"
    with pytest.raises(ValueError, match="has child relations"):
        update_component_inputs(tree, sn, component_bindings(tree, sn),
                                {**values, "HV Hybrid SN": "RENAMED-HV"})
    tree.append(dict(tree[0]))
    values["HV Hybrid SN"] = "SHOULD-NOT-REPLACE"
    updated = update_component_inputs(tree, sn, component_bindings(tree, sn), values)
    assert updated[0] == updated[-1] == tree[0]
