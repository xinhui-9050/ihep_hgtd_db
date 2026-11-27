from pathlib import Path
import csv
import io
import json

import pytest
from streamlit.testing.v1 import AppTest


def app_code(store_path, input_path=None):
    """Use production assets with every mutable file inside the test workspace."""
    root = Path(__file__).resolve().parents[1]
    code = (root / "app.py").read_text().replace(
        'ROOT = Path(__file__).parent', f'ROOT = Path({str(root)!r})')
    code = code.replace('ROOT / "data" / "imported" / "modules.json"',
                        f'Path({str(store_path)!r})')
    if input_path is not None:
        code = code.replace('ROOT / "input"', f'Path({str(input_path)!r})')
    return code


def seed_workspace_csv(store_path):
    """Explicitly migrate a test's legacy JSON fixture into its CSV source."""
    from metrology.import_store import empty_module_data, load_store
    from metrology.txt_import import template_fields

    store = load_store(store_path)
    data_path = store_path.parent.parent / "data.csv"
    parttree_path = data_path.with_name("parttree.csv")
    data_path.parent.mkdir(parents=True, exist_ok=True)
    records = list(store["modules"].values())
    fields = list(dict.fromkeys(list(empty_module_data().columns)
                               + [field for record in records for field in record["measurements"]]))
    with data_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(record["measurements"] for record in records)
    with parttree_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=template_fields("parttree.csv"))
        writer.writeheader()
        writer.writerows(row for record in records for row in record["parttree"])
    return data_path, parttree_path


def update_csv(path, sn, **values):
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    for row in rows:
        if row["SERIAL_NUMBER"] == sn:
            row.update(values)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture(autouse=True)
def isolated_ui_import_snapshot(monkeypatch, tmp_path):
    """Exercise real CSV read/write paths without touching the user's files."""
    import pandas as pd
    from metrology import import_store
    from metrology.data_loader import load_data

    root = Path(__file__).resolve().parents[1]
    data = load_data(root / "data" / "data.csv")
    # Each date scenario seeds its own values, independent of live CSV edits.
    data["ASSEMBLY_DATE"] = pd.NA
    records = data.astype(object).where(pd.notna(data), None).to_dict("records")
    snapshot = {"schema_version": 1, "revision": 1, "modules": {
        row["SERIAL_NUMBER"]: {
            "measurements": row,
            "parttree": import_store.default_parttree(row["SERIAL_NUMBER"]),
            "source": {"filename": "test-fixture.TXT", "imported_at": "test-fixture"},
        } for row in records
    }}
    store_path = tmp_path / "workspace" / "data" / "imported" / "modules.json"
    store_path.parent.mkdir(parents=True)
    store_path.write_text(json.dumps(snapshot, allow_nan=False))
    data_path, parttree_path = seed_workspace_csv(store_path)
    original_from_file = AppTest.from_file

    def isolated_app(script_path, *args, **kwargs):
        if Path(script_path).resolve() == root / "app.py":
            return AppTest.from_string(app_code(store_path), *args, **kwargs)
        return original_from_file(script_path, *args, **kwargs)

    monkeypatch.setattr(AppTest, "from_file", staticmethod(isolated_app))
    return {"store_path": store_path, "data_path": data_path, "parttree_path": parttree_path}


def preserve_open_rows(app):
    # AppTest does not round-trip stateful expander values like the browser does.
    for button in app.button:
        for prefix in ("edit_info_", "cancel_edit_", "cancel_delete_"):
            if button.key and button.key.startswith(prefix):
                app.session_state[f"module_detail_{button.key[len(prefix):]}"] = True


def click(app, label):
    preserve_open_rows(app)
    next(button for button in app.button if button.label == label).click()
    app.run(timeout=30)
    assert not app.exception


def open_module_editor(app, sn):
    if not any(button.key == f"edit_info_{sn}" for button in app.button):
        preserve_open_rows(app)
        app.session_state[f"module_detail_{sn}"] = True
        app.run(timeout=30)
    preserve_open_rows(app)
    app.button(key=f"edit_info_{sn}").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["module_edit"]["sn"] == sn


def test_home_has_persistent_sidebar_single_page_and_no_llm(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("LLM must remain hidden")
    monkeypatch.setattr("llm_adapter.tool_router.run_natural_language_request", unexpected)
    app = AppTest.from_file("app.py").run(timeout=30)
    assert not app.exception
    assert not app.multiselect
    assert not app.sidebar.multiselect
    assert len(app.text_input) == 0
    assert len(app.tabs) == 0
    assert not app.radio
    assert not app.get("file_uploader")
    assert not app.get("download_button")
    assert [item.value for item in app.subheader] == ["Overview", "Assembly progress"]
    assert not any("Batch summary" in item.value for item in app.subheader)
    assert len(app.image) == 4
    assert len(app.dataframe) == 1
    assert app.dataframe[0].value.columns.tolist() == [
        "Assembly date", "Assembled", "Cumulative", "Good for loading",
        "Good as spare", "Bad", "Unknown",
    ]
    assert not any('class="loading-criteria"' in item.value for item in app.markdown)
    assert [button.label for button in app.sidebar.button] == [
        "Overview", "Module Info", "Import TXT", "Import parttree", "Export", "Reload data",
    ]
    assert next(button for button in app.sidebar.button if button.label == "Export").disabled
    click(app, "Module Info")
    assert len(app.multiselect) == 1
    assert [item.value for item in app.subheader] == ["Module List Summary", "Statistics", "Plots"]
    assert len(app.image) == 1
    assert len(app.dataframe) == 1  # Statistics only; module details are lazy.
    assert app.radio[0].proto.horizontal
    assert not app.selectbox
    assert any("module-list-header" in item.value and "STATUS" in item.value for item in app.markdown)
    for status in ["GOOD_FOR_LOADING", "GOOD_AS_SPARE", "BAD", "UNKNOWN"]:
        assert app.button(key=f"filter_{status}").label


def test_empty_csv_has_no_stale_json_fallback(isolated_ui_import_snapshot):
    paths = isolated_ui_import_snapshot
    data_path = paths["data_path"]
    header = data_path.read_text().splitlines()[0]
    data_path.write_text(header + "\n")
    # Delete relationships along with the CSV rows; existing JSON is only history.
    tree_header = paths["parttree_path"].read_text().splitlines()[0]
    paths["parttree_path"].write_text(tree_header + "\n")
    before = paths["store_path"].read_bytes()
    app = AppTest.from_file("app.py").run(timeout=30)
    assert not app.exception and not app.image
    assert any("No modules in data/data.csv" in item.value for item in app.info)
    assert paths["store_path"].read_bytes() == before
    app.session_state["selected_serial_numbers"] = ["OLD-CSV-SN"]
    click(app, "Module Info")
    assert app.multiselect[0].options == []
    assert app.multiselect[0].value == []
    assert next(button for button in app.sidebar.button if button.label == "Export").disabled


def test_csv_is_loaded_without_json_and_reread_after_external_edits(isolated_ui_import_snapshot):
    paths = isolated_ui_import_snapshot
    paths["store_path"].unlink()
    app = AppTest.from_file("app.py").run(timeout=30)
    assert not app.exception
    assert int(app.metric[0].value) > 0
    assert not paths["store_path"].exists()  # Reading never silently saves a snapshot.
    click(app, "Module Info")
    sn = "20WMOHP1000020"
    app.multiselect[0].set_value([sn]).run(timeout=30)
    update_csv(paths["data_path"], sn, BATCH="CSV-UPDATED", MODULE_WIDTH="40.49001")
    click(app, "Reload data")
    app.session_state[f"module_detail_{sn}"] = True
    app.run(timeout=30)
    row = next(item for item in app.expander if sn in item.label)
    details = row.dataframe[0].value.set_index("FIELD")
    assert details.loc["BATCH", "VALUE"] == "CSV-UPDATED"
    assert float(details.loc["MODULE_WIDTH", "VALUE"]) == pytest.approx(40.49001)
    assert not paths["store_path"].exists()


def test_csv_only_module_metadata_and_components_save_back_to_csv(isolated_ui_import_snapshot):
    from metrology.import_store import load_store

    paths = isolated_ui_import_snapshot
    paths["store_path"].unlink()
    sn = "20WMOHP1000020"
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    open_module_editor(app, sn)
    fields = {widget.label: widget for widget in app.text_input}
    fields["BATCH"].set_value("CSV-SAVED")
    fields["GLUE_WEIGHT"].set_value("12.3")
    fields["HV Hybrid SN"].set_value("CSV-HYBRID")
    click(app, "Save module metadata")
    assert not app.error
    with paths["data_path"].open(newline="") as handle:
        rows = {row["SERIAL_NUMBER"]: row for row in csv.DictReader(handle)}
    assert rows[sn]["BATCH"] == "CSV-SAVED"
    assert float(rows[sn]["GLUE_WEIGHT"]) == pytest.approx(12.3)
    saved = load_store(paths["store_path"])["modules"][sn]
    assert saved["parttree"][0]["child_serial_number"] == "CSV-HYBRID"
    with paths["parttree_path"].open(newline="") as handle:
        assert any(row["parent_serial_number"] == sn and row["child_serial_number"] == "CSV-HYBRID"
                   for row in csv.DictReader(handle))


def test_external_csv_edit_blocks_stale_form_without_json_revision_change(isolated_ui_import_snapshot):
    paths = isolated_ui_import_snapshot
    sn = "20WMOHP1000020"
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    open_module_editor(app, sn)
    next(widget for widget in app.text_input if widget.label == "BATCH").set_value("STALE")
    update_csv(paths["data_path"], sn, BATCH="EXTERNAL-CSV")
    before_csv = paths["data_path"].read_bytes()
    before_store = paths["store_path"].read_bytes()
    click(app, "Save module metadata")
    assert any("data changed" in item.value.lower() for item in app.error)
    assert paths["data_path"].read_bytes() == before_csv
    assert paths["store_path"].read_bytes() == before_store
    click(app, "Cancel")
    row = next(item for item in app.expander if sn in item.label)
    assert row.dataframe[0].value.set_index("FIELD").loc["BATCH", "VALUE"] == "EXTERNAL-CSV"


def test_assembly_date_edit_validate_save_and_clear(isolated_ui_import_snapshot):
    paths = isolated_ui_import_snapshot
    sn = "20WMOHP1000020"
    update_csv(paths["data_path"], sn, ASSEMBLY_DATE="")
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    app.multiselect[0].set_value([sn]).run(timeout=30)
    app.session_state[f"module_detail_{sn}"] = True
    app.run(timeout=30)
    panel = next(panel for panel in app.expander if sn in panel.label)
    details = panel.dataframe[0].value.set_index("FIELD")
    assert details.loc["ASSEMBLY_DATE", "VALUE"] == ""
    assert details.index.get_loc("ASSEMBLY_DATE") == details.index.get_loc("BATCH") + 1

    open_module_editor(app, sn)
    date = next(widget for widget in app.text_input if widget.label == "ASSEMBLY_DATE")
    assert date.value == "" and not date.disabled
    assert date.proto.placeholder == "YYYY-MM-DD"
    labels = [widget.label for widget in app.text_input]
    assert labels.index("ASSEMBLY_DATE") == labels.index("BATCH") + 1
    date.set_value("2026-11-18")
    click(app, "Save module metadata")
    assert not app.error
    with paths["data_path"].open(newline="") as handle:
        rows = {row["SERIAL_NUMBER"]: row for row in csv.DictReader(handle)}
    assert rows[sn]["ASSEMBLY_DATE"] == "2026-11-18"
    panel = next(panel for panel in app.expander if sn in panel.label)
    assert panel.dataframe[0].value.set_index("FIELD").loc["ASSEMBLY_DATE", "VALUE"] == "2026-11-18"

    click(app, "Overview")
    assert not app.exception
    progress = app.dataframe[0].value.set_index("Assembly date")
    assert int(progress.loc["2026-11-18", "Assembled"]) == 1
    assert int(progress.loc["2026-11-18", "Cumulative"]) == 1
    assert int(progress.loc["Date not recorded", "Assembled"]) == len(rows) - 1
    assert progress.loc["Date not recorded", "Cumulative"] == ""
    click(app, "Module Info")

    open_module_editor(app, sn)
    next(widget for widget in app.text_input if widget.label == "ASSEMBLY_DATE").set_value("2026-02-30")
    before = {key: path.read_bytes() for key, path in paths.items()}
    click(app, "Save module metadata")
    assert any("ASSEMBLY_DATE" in item.value for item in app.error)
    assert {key: path.read_bytes() for key, path in paths.items()} == before

    next(widget for widget in app.text_input if widget.label == "ASSEMBLY_DATE").set_value("")
    click(app, "Save module metadata")
    assert not app.error
    with paths["data_path"].open(newline="") as handle:
        rows = {row["SERIAL_NUMBER"]: row for row in csv.DictReader(handle)}
    assert rows[sn]["ASSEMBLY_DATE"] == ""
    panel = next(panel for panel in app.expander if sn in panel.label)
    assert panel.dataframe[0].value.set_index("FIELD").loc["ASSEMBLY_DATE", "VALUE"] == ""


def test_uploaded_txt_confirmation_writes_csv_and_preserves_batch_and_parttree(
        isolated_ui_import_snapshot, monkeypatch):
    from tests.test_txt_import import sample_txt

    paths = isolated_ui_import_snapshot
    sn = "20WMOHP1000020"
    update_csv(paths["data_path"], sn, BATCH="CSV-BATCH", MODULE_WEIGHT="3718.3")
    upload = io.BytesIO(sample_txt().encode())
    upload.name = "P1000020.TXT"
    monkeypatch.setattr("frontend.transfers.st.file_uploader", lambda *args, **kwargs: [upload])
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Import TXT")
    before_csv = paths["data_path"].read_bytes()
    before_tree = paths["parttree_path"].read_bytes()
    click(app, "Preview uploaded TXT")
    assert paths["data_path"].read_bytes() == before_csv
    click(app, "Import confirmed TXT")
    assert any("already exists" in error.value for error in app.error)
    assert paths["data_path"].read_bytes() == before_csv
    app.checkbox[0].set_value(True).run(timeout=30)
    click(app, "Import confirmed TXT")
    assert not app.error
    with paths["data_path"].open(newline="") as handle:
        rows = {row["SERIAL_NUMBER"]: row for row in csv.DictReader(handle)}
    assert rows[sn]["BATCH"] == "CSV-BATCH"
    assert float(rows[sn]["MODULE_WEIGHT"]) == pytest.approx(3718.3)
    from metrology.txt_import import convert_txt
    assert float(rows[sn]["MODULE_WIDTH"]) == pytest.approx(float(convert_txt(sample_txt(), upload.name)["MODULE_WIDTH"]))
    assert list(csv.DictReader(io.StringIO(paths["parttree_path"].read_text()))) == list(
        csv.DictReader(io.StringIO(before_tree.decode())))


def test_parttree_import_preview_confirmation_and_file_reload(isolated_ui_import_snapshot, monkeypatch):
    from metrology.txt_import import template_fields

    paths = isolated_ui_import_snapshot
    sn = "20WMOHP1000020"
    payload = io.StringIO(newline="")
    writer = csv.writer(payload)
    writer.writerow(template_fields("parttree.csv"))
    writer.writerows([
        ["Module", sn, "Hybrid", "IMPORTED-HV", "HV"],
        ["Hybrid", "IMPORTED-HV", "Sensor", "IMPORTED-SENSOR", ""],
        ["Module", sn, "Module_flex", "IMPORTED-FLEX", ""],
    ])
    upload = io.BytesIO(payload.getvalue().encode())
    upload.name = "parttree.csv"
    monkeypatch.setattr("frontend.transfers.st.file_uploader", lambda *args, **kwargs: upload)
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Import parttree")
    before = paths["parttree_path"].read_bytes()
    click(app, "Preview parttree")
    assert paths["parttree_path"].read_bytes() == before
    app.checkbox[0].set_value(True).run(timeout=30)
    click(app, "Import confirmed parttree")
    assert not app.error
    click(app, "Module Info")
    app.session_state[f"module_detail_{sn}"] = True
    app.session_state[f"parttree_detail_{sn}"] = True
    app.run(timeout=30)
    assert not app.exception
    assert "module_edit" not in app.session_state
    module_panel = next(panel for panel in app.expander if sn in panel.label)
    tree_panel = next(panel for panel in module_panel.expander if panel.label == "Component relationships")
    assert tree_panel.dataframe[0].value["child_serial_number"].tolist() == [
        "IMPORTED-HV", "IMPORTED-SENSOR", "IMPORTED-FLEX",
    ]
    assert not any(button.label == "Save module metadata" for button in app.button)
    open_module_editor(app, sn)
    fields = {widget.label: widget for widget in app.text_input}
    assert fields["HV Hybrid SN"].value == "IMPORTED-HV"
    assert fields["Flex SN"].value == "IMPORTED-FLEX"
    with paths["parttree_path"].open(newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames, rows = reader.fieldnames, list(reader)
    assert any(row["child_serial_number"] == "IMPORTED-SENSOR" for row in rows)
    assert any(row["parent_serial_number"] == "20WMOHP1000021" for row in rows)
    for row in rows:
        if row["child_serial_number"] == "IMPORTED-FLEX":
            row["child_serial_number"] = "EXTERNAL-FLEX"
    with paths["parttree_path"].open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    click(app, "Reload data")
    assert "module_edit" not in app.session_state
    open_module_editor(app, sn)
    assert next(widget for widget in app.text_input if widget.label == "Flex SN").value == "EXTERNAL-FLEX"


def test_module_details_toggle_inline_and_plots_follow_filter():
    app = AppTest.from_file("app.py").run(timeout=30)
    total = app.metric[0].value
    click(app, "Module Info")
    sn, second = "20WMOHP1000020", "20WMOHP1000021"
    app.multiselect[0].set_value([sn, second]).run(timeout=30)
    assert not app.exception
    assert len(app.expander) == 2
    assert sn in app.expander[0].label and second in app.expander[1].label
    assert len(app.dataframe) == 1
    app.session_state[f"module_detail_{sn}"] = True
    app.run(timeout=30)
    assert not app.exception
    # Details belong to that row, before the next row, not a separate bottom panel.
    assert len(app.expander[0].dataframe) == 1
    assert len(app.expander[1].dataframe) == 0
    styles = app.expander[0].dataframe[0].proto.arrow_data.styler.styles
    assert "#000000" in styles and "#808080" in styles
    detail = app.expander[0].dataframe[0].value.set_index("FIELD")
    assert detail.loc["SERIAL_NUMBER", "VALUE"] == sn
    assert {"VALUE", "MIN", "MAX", "PASS"} <= set(detail.columns)
    assert "REQUIRED" not in detail.columns
    assert detail.index[detail.index.get_loc("MODULE_LENGTH") + 1] == "ASIC_GAP"
    for field in ("ASIC_MF_EDGE_OUTER_HV", "ASIC_MF_EDGE_CENTER_LV", "HV_OUTER", "LV_CENTER", "HV_MEAN", "LV_MEAN"):
        assert float(detail.loc[field, "MIN"]) == 2.0
        assert float(detail.loc[field, "MAX"]) == 2.4
        assert detail.loc[field, "PASS"] != ""
    for field in ("GAP_SENSORS_CONNECTOR_SIDE", "GAP_SENSORS_WB_SIDE"):
        assert float(detail.loc[field, "MIN"]) == 50
        assert float(detail.loc[field, "MAX"]) == 200
    # AppTest's Expander is not a Widget and does not round-trip its open state;
    # supply both states, as the browser would in the next widget-state snapshot.
    app.session_state[f"module_detail_{sn}"] = True
    app.session_state[f"module_detail_{second}"] = True
    app.run(timeout=30)
    first_panel = next(panel for panel in app.expander if sn in panel.label)
    second_panel = next(panel for panel in app.expander if second in panel.label)
    assert len(first_panel.dataframe) == len(second_panel.dataframe) == 1
    app.session_state[f"module_detail_{sn}"] = False
    app.session_state[f"module_detail_{second}"] = True
    app.run(timeout=30)
    first_panel = next(panel for panel in app.expander if sn in panel.label)
    second_panel = next(panel for panel in app.expander if second in panel.label)
    assert not first_panel.dataframe
    assert len(second_panel.dataframe) == 1
    app.session_state[f"module_detail_{second}"] = False
    app.run(timeout=30)
    for plot_type in ["Histograms", "ASIC MF Edge"]:
        next(widget for widget in app.radio if widget.label == "Plot").set_value(plot_type)
        app.run(timeout=30)
        assert not app.exception
        assert len(app.image) == 1
    click(app, "Overview")
    assert len(app.image) == 4
    assert not app.multiselect
    assert app.metric[0].value == total
    assert next(button for button in app.sidebar.button if button.label == "Export").disabled
    app.run(timeout=30)  # Selection survives more than one hidden-widget rerun.
    click(app, "Module Info")
    assert app.multiselect[0].value == [sn, second]
    assert not app.tabs
    assert len(app.image) == 1


def test_status_buttons_filter_and_toggle_off():
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    original = len(app.expander)
    for status, label in [("GOOD_FOR_LOADING", "GOOD"), ("GOOD_AS_SPARE", "SPARE"),
                          ("BAD", "BAD"), ("UNKNOWN", "UNKNOWN")]:
        app.button(key=f"filter_{status}").click().run(timeout=30)
        assert not app.exception
        assert all(row.label.endswith(f"**{label}**") for row in app.expander)
        assert all(not row.dataframe for row in app.expander)
        app.button(key=f"filter_{status}").click().run(timeout=30)
        assert len(app.expander) == original
    app.multiselect[0].select("20WMOHP1000020").run(timeout=30)
    other = "UNKNOWN" if app.expander[0].label.endswith("**BAD**") else "BAD"
    app.button(key=f"filter_{other}").click().run(timeout=30)
    assert not app.exception
    assert not app.expander
    assert not app.image
    assert any("No modules in this status" in item.value for item in app.info)


def test_all_histogram_groups_follow_module_and_status_selection(monkeypatch):
    from metrology.histograms import HISTOGRAM_GROUPS, plot_metrology_histograms

    plotted = []

    def record_plot(df, group, bins):
        plotted.append((df["SERIAL_NUMBER"].tolist(), group, bins))
        return plot_metrology_histograms(df, group, bins)

    monkeypatch.setattr("frontend.pages.plot_metrology_histograms", record_plot)
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    selected = ["20WMOHP1000020", "20WMOHP1000021"]
    app.multiselect[0].set_value(selected).run(timeout=30)
    next(widget for widget in app.radio if widget.label == "Plot").set_value("Histograms").run(timeout=30)
    for group in HISTOGRAM_GROUPS:
        menu = next(widget for widget in app.radio if widget.label == "Measurement group")
        assert menu.proto.horizontal
        menu.set_value(group).run(timeout=30)
        assert not app.exception and len(app.image) == 1
        assert plotted[-1] == (selected, group, 20)
    app.slider[0].set_value(10).run(timeout=30)
    assert plotted[-1][2] == 10
    app.multiselect[0].set_value(selected[1:]).run(timeout=30)
    assert plotted[-1][0] == selected[1:]
    app.multiselect[0].set_value([]).run(timeout=30)
    app.button(key="filter_GOOD_FOR_LOADING").click().run(timeout=30)
    assert not app.exception
    visible = [sn for sn in app.multiselect[0].options if any(sn in row.label for row in app.expander)]
    assert visible and plotted[-1][0] == visible


def test_module_row_cells_and_status_colors():
    from ui_tables import module_row_label
    label = module_row_label({"SERIAL_NUMBER": "TEST_1", "BATCH": None,
                              "MODULE_WIDTH": 40.5, "MODULE_LENGTH": None, "STATUS": "SPARE"})
    assert "` TEST_1 `" in label and "` — `" in label
    assert "` 40.50000 `" in label
    assert label.endswith("**SPARE**")
    assert "`` x`y ``" in module_row_label({
        "SERIAL_NUMBER": "x`y", "STATUS": "UNKNOWN",
    })
    css = (Path(__file__).resolve().parents[1] / "ui.css").read_text()
    assert '[data-testid="stExpander"] > details' in css
    assert 'summary:not([data-testid="stExpanderDetails"] summary)' in css
    assert 'grid-template-columns: var(--module-columns)' in css
    header_rule = css.split('[data-testid="stMarkdownContainer"]:has(> .module-list-header)', 1)[1].split('}', 1)[0]
    assert 'margin-bottom: 0;' in header_rule
    for status, background in [("good", "#dcfce7"), ("spare", "#fef08a"),
                               ("bad", "#fee2e2"), ("unknown", "#e5e7eb")]:
        assert f'st-key-module_row_{status}_' in css
        assert background in css


def test_combined_details_preserve_backend_checks():
    import pandas as pd
    from ui_tables import module_detail_table
    values = {"MODULE_WIDTH": 40.5, "ROTATION_ANGLE_ASIC_MF_HV": .1,
              "BATCH": None, "ASIC_GAP": 450, "MODULE_WEIGHT": 3000}
    checks = {
        "MODULE_WIDTH": {"VALUE": 40.5, "MIN": 40.28, "MAX": 40.53, "PASS": True},
        "HV_ROTATION": {"VALUE": .1, "MIN": -.1, "MAX": .1, "PASS": False},
        "ASIC_GAP": {"VALUE": 450, "VISIBLE": False},
        "GLUE_WEIGHT": {"VALUE": None, "PASS": None, "ENABLED": False},
        "WB_FAILED": {"VALUE": None, "PASS": None},
    }
    table = module_detail_table(values, checks)
    assert table.index.is_unique
    assert "HV_ROTATION" not in table.index
    assert table.loc["ROTATION_ANGLE_ASIC_MF_HV", "PASS"] == "❌"
    assert table.loc["MODULE_WIDTH", "PASS"] == "✅"
    assert "ASIC_GAP" not in table.index
    assert table.loc["GLUE_WEIGHT", "PASS"] == "SKIPPED"
    assert table.loc["WB_FAILED", "PASS"] == "⚠ MISSING"
    assert pd.isna(table.loc["MODULE_WEIGHT", "PASS"])
    assert pd.isna(table.loc["BATCH", "VALUE"])


def test_only_field_text_uses_enabled_state_not_pass_result():
    from ui_tables import module_detail_table, styled_module_detail_table
    values = {"SERIAL_NUMBER": "SN-1", "MODULE_WIDTH": None, "ASIC_GAP": 400}
    checks = {
        "MODULE_WIDTH": {"VALUE": None, "PASS": None, "ENABLED": True},
        "HV_ROTATION": {"VALUE": .2, "PASS": False, "ENABLED": True},
        "GLUE_WEIGHT": {"VALUE": None, "PASS": None, "ENABLED": False},
        "ASIC_GAP": {"VALUE": 400, "PASS": True, "ENABLED": False, "VISIBLE": False},
    }
    styled = styled_module_detail_table(values, checks)
    assert styled.data.equals(module_detail_table(values, checks).reset_index().fillna(""))
    styled._compute()
    fields = styled.data["FIELD"].tolist()
    assert "ASIC_GAP" not in fields
    assert styled.ctx[(fields.index("MODULE_WIDTH"), 0)] == [("color", "#000000")]
    assert styled.ctx[(fields.index("ROTATION_ANGLE_ASIC_MF_HV"), 0)] == [("color", "#000000")]
    assert styled.ctx[(fields.index("GLUE_WEIGHT"), 0)] == [("color", "#808080")]
    assert not styled.ctx.get((fields.index("SERIAL_NUMBER"), 0))
    assert all(column == 0 for row, column in styled.ctx)


def test_missing_detail_cells_render_blank_without_changing_values():
    import pandas as pd
    from ui_tables import module_detail_table, styled_module_detail_table
    values = {"BATCH": None, "NAN_VALUE": float("nan"), "NA_VALUE": pd.NA,
              "ZERO": 0, "FALSE_FLAG": False}
    styled = styled_module_detail_table(values, {})
    rendered = styled._translate(sparse_index=False, sparse_cols=False)["body"]
    display = {
        row[1]["display_value"]: row[2]["display_value"] for row in rendered
    }  # index, FIELD, VALUE
    assert display == {"BATCH": "", "NAN_VALUE": "", "NA_VALUE": "", "ZERO": "0", "FALSE_FLAG": "False"}
    assert not styled.data.isna().any().any()
    assert module_detail_table(values, {})["VALUE"].isna().sum() == 3


def test_streamlit_receives_blank_cells_in_every_detail_column():
    from streamlit import dataframe_util
    app = AppTest.from_string('''
import streamlit as st
from ui_tables import styled_module_detail_table
values = {"SERIAL_NUMBER": "TEST", "ZERO": 0, "FLAG": False, "NAN": float("nan")}
checks = {
    "GLUE_WB": {"VALUE": None, "PASS": None},
    "MODULE_WIDTH": {"VALUE": 40.4, "MIN": 40.28, "MAX": 40.53, "PASS": True},
}
st.dataframe(styled_module_detail_table(values, checks), hide_index=True)
''').run(timeout=30)
    assert not app.exception
    # Check the actual Arrow payload, not just Styler's HTML display values.
    table = dataframe_util.convert_arrow_bytes_to_pandas_df(app.dataframe[0].proto.arrow_data.data).set_index("FIELD")
    assert not table.isna().any().any()
    assert table.loc["SERIAL_NUMBER", ["MIN", "MAX", "PASS"]].tolist() == ["", "", ""]
    assert table.loc["GLUE_WB", ["VALUE", "MIN", "MAX"]].tolist() == ["", "", ""]
    assert table.loc["GLUE_WB", "PASS"] == "⚠ MISSING"
    assert table.loc["NAN", "VALUE"] == ""
    assert table.loc["ZERO", "VALUE"] == "0"
    assert table.loc["FLAG", "VALUE"] == "False"
    assert table.loc["MODULE_WIDTH", "PASS"] == "✅"


@pytest.mark.parametrize("value", [True, False, None])
def test_boolean_value_replaces_required_column_without_filling_missing(value):
    import pandas as pd
    from ui_tables import module_detail_table
    checks = {"GLUE_WB": {"VALUE": value, "REQUIRED": False, "PASS": None}}
    table = module_detail_table({}, checks)
    assert "REQUIRED" not in table.columns
    if value is None:
        assert pd.isna(table.loc["GLUE_WB", "VALUE"])
    else:
        assert table.loc["GLUE_WB", "VALUE"] == str(value)
    assert checks["GLUE_WB"]["REQUIRED"] is False  # Display only; backend unchanged.


@pytest.mark.parametrize("enabled,passed,expected", [
    (True, True, "✅"), (True, False, "❌"), (True, None, "⚠ MISSING"),
    (False, True, "SKIPPED"), (False, False, "SKIPPED"), (False, None, "SKIPPED"),
])
def test_pass_marker_distinguishes_enabled_missing_from_disabled(enabled, passed, expected):
    from copy import deepcopy
    import pandas as pd
    from ui_tables import module_detail_table
    checks = {
        "HV_MEAN": {"VALUE": None, "PASS": passed, "ENABLED": enabled},
        "ASIC_GAP": {"VALUE": None, "PASS": None, "VISIBLE": False},
    }
    original = deepcopy(checks)
    table = module_detail_table({"SERIAL_NUMBER": "TEST"}, checks)
    assert table.loc["HV_MEAN", "PASS"] == expected
    assert pd.isna(table.loc["SERIAL_NUMBER", "PASS"])
    assert "ASIC_GAP" not in table.index
    assert checks == original


def test_old_trace_and_llm_selection_are_not_shown_or_applied():
    app = AppTest.from_file("app.py").run(timeout=30)
    app.session_state["last_evaluation_trace"] = {"request": "old request"}
    app.session_state["pending_serial_number_selection"] = ["20WMOHP1000020"]
    app.run(timeout=30)
    assert not app.exception
    assert not app.multiselect
    click(app, "Module Info")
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
    click(app, "Module Info")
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
    nested = input_path / "metrology" / "module" / "20260909" / "data"
    nested.mkdir(parents=True)
    (nested / "P1000099.TXT").write_text(sample_txt())
    (input_path / "bad.txt").write_text("WID 40\n")
    store_path = tmp_path / "data" / "imported" / "modules.json"
    data_path, parttree_path = seed_workspace_csv(store_path)
    code = app_code(store_path, input_path)
    app = AppTest.from_string(code).run(timeout=30)
    assert not store_path.exists()
    click(app, "Import TXT")
    click(app, "Read input/ TXT")
    assert len(app.warning) == 1 and "invalid files" in app.warning[0].value
    assert not store_path.exists()  # Recursive preview is read-only until confirmation.
    click(app, "Import confirmed TXT")
    click(app, "Module Info")
    assert "20WMOHP1000099" in app.multiselect[0].options
    assert load_store(store_path)["revision"] == 1
    assert load_store(store_path)["modules"]["20WMOHP1000099"]["source"]["relative_path"] == "metrology/module/20260909/data/P1000099.TXT"
    with data_path.open(newline="") as handle:
        saved_csv = list(csv.DictReader(handle))
    assert [row["SERIAL_NUMBER"] for row in saved_csv] == ["20WMOHP1000099"]
    assert float(saved_csv[0]["MODULE_WIDTH"]) > 0
    assert not app.get("file_uploader")
    app.multiselect[0].select("20WMOHP1000099").run(timeout=30)
    assert not app.exception
    assert not app.text_input
    open_module_editor(app, "20WMOHP1000099")
    assert [widget.label for widget in app.text_input][:3] == ["HV Hybrid SN", "LV Hybrid SN", "Flex SN"]
    app.text_input[0].set_value("HV-MANUAL")
    click(app, "Save module metadata")
    assert load_store(store_path)["modules"]["20WMOHP1000099"]["parttree"][0]["child_serial_number"] == "HV-MANUAL"
    assert load_store(store_path)["revision"] == 2
    with parttree_path.open(newline="") as handle:
        saved_tree = list(csv.DictReader(handle))
    assert saved_tree[0]["child_serial_number"] == "HV-MANUAL"
    assert not app.text_input

    open_module_editor(app, "20WMOHP1000099")
    assert app.text_input[0].value == "HV-MANUAL"
    app.session_state[f"parttree_{app.session_state['module_edit']['key']}"] = {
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
    open_module_editor(app, "20WMOHP1000099")
    app.text_input[2].set_value("FLEX-MANUAL")
    click(app, "Save module metadata")
    tree = load_store(store_path)["modules"]["20WMOHP1000099"]["parttree"]
    assert tree[-1]["child_serial_number"] == "SENSOR-1"
    assert tree[2]["child_serial_number"] == "FLEX-MANUAL"

    restarted = AppTest.from_string(code).run(timeout=30)
    assert not restarted.exception
    assert not restarted.multiselect
    click(restarted, "Module Info")
    assert "20WMOHP1000099" in restarted.multiselect[0].options
    open_module_editor(restarted, "20WMOHP1000099")
    assert [widget.value for widget in restarted.text_input][:3] == ["HV-MANUAL", "", "FLEX-MANUAL"]
    row = next(item for item in restarted.expander if "20WMOHP1000099" in item.label)
    tree = next(frame.value for frame in row.dataframe if "child_serial_number" in frame.value.columns)
    assert "SENSOR-1" in tree["child_serial_number"].tolist()


def test_inline_edit_needs_no_selection_and_cancel_discards_draft(monkeypatch):
    from metrology.txt_import import TXT_FIELDS

    def unexpected(*args, **kwargs):
        raise AssertionError("Opening/cancelling an editor must not save")
    monkeypatch.setattr("frontend.editor.save_module_details", unexpected)
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    assert not app.text_input
    assert app.multiselect[0].value == []
    sn = "20WMOHP1000020"
    open_module_editor(app, sn)
    row = next(item for item in app.expander if sn in item.label)
    assert not app.sidebar.text_input
    saved = app.session_state["module_edit"]["record"]["measurements"]
    inputs = {widget.label: widget for widget in row.text_input}
    assert inputs["BATCH"].value == str(saved["BATCH"])
    assert not inputs["BATCH"].disabled
    assert inputs["SERIAL_NUMBER"].value == sn
    assert inputs["SERIAL_NUMBER"].disabled
    assert float(inputs["MODULE_WIDTH"].value) == float(saved["MODULE_WIDTH"])
    assert all(inputs[field].disabled for field in TXT_FIELDS)
    assert not inputs["GLUE_WB"].disabled
    # Existing measurements live inside the form, not in a separate reference table.
    assert not any("FIELD" in frame.value.columns for frame in row.dataframe)
    first_key = app.session_state["module_edit"]["key"]
    app.text_input[0].set_value("UNSAVED-HYBRID")
    click(app, "Cancel")
    assert not app.text_input
    assert "module_edit" not in app.session_state
    open_module_editor(app, sn)
    assert app.text_input[0].value == ""
    assert app.session_state["module_edit"]["key"] != first_key
    second = "20WMOHP1000021"
    preserve_open_rows(app)
    app.session_state[f"module_detail_{second}"] = True
    app.run(timeout=30)
    assert app.button(key=f"edit_info_{second}").disabled
    preserve_open_rows(app)
    app.session_state[f"module_detail_{sn}"] = False
    app.run(timeout=30)
    assert not app.text_input and "module_edit" not in app.session_state
    assert not app.button(key=f"edit_info_{second}").disabled
    open_module_editor(app, sn)
    click(app, "Overview")
    assert not app.text_input and "module_edit" not in app.session_state


def test_inline_delete_confirm_cancel_stale_and_last_module(tmp_path):
    from metrology.import_store import empty_module_data, import_records, load_store, save_module_details
    from metrology.txt_import import preview_txt_files
    from tests.test_txt_import import sample_txt

    root = Path(__file__).resolve().parents[1]
    store_path = tmp_path / "data" / "imported" / "modules.json"
    records, _ = preview_txt_files([("T1000001.TXT", sample_txt().encode())])
    base = empty_module_data()
    import_records(store_path, records, base, expected_revision=0)
    sn = "20WMOHT1000001"
    data_path, _ = seed_workspace_csv(store_path)
    code = app_code(store_path)
    app = AppTest.from_string(code).run(timeout=30)
    click(app, "Module Info")
    app.multiselect[0].select(sn).run(timeout=30)
    app.session_state[f"module_detail_{sn}"] = True
    app.run(timeout=30)
    before = store_path.read_bytes()
    assert not any(button.label == "Delete module" for button in app.button)
    open_module_editor(app, sn)
    assert any(panel.label == "Delete this module" for panel in app.expander)
    click(app, "Delete module")
    assert sn in app.warning[0].value
    assert not any(button.label == "Save module metadata" for button in app.button)
    click(app, "Confirm deletion")
    assert any("exact module SN" in error.value for error in app.error)
    assert store_path.read_bytes() == before
    click(app, "Cancel deletion")
    assert store_path.read_bytes() == before and "module_delete" not in app.session_state
    open_module_editor(app, sn)
    click(app, "Delete module")
    click(app, "Overview")
    assert "module_delete" not in app.session_state
    click(app, "Module Info")
    app.session_state[f"module_detail_{sn}"] = True
    app.run(timeout=30)
    open_module_editor(app, sn)
    click(app, "Delete module")
    record = load_store(store_path)["modules"][sn]
    save_module_details(store_path, sn, base, {"BATCH": "EXTERNAL"}, record["parttree"], expected_revision=1)
    update_csv(data_path, sn, BATCH="EXTERNAL")
    external = store_path.read_bytes()
    app.text_input[0].set_value(sn)
    click(app, "Confirm deletion")
    assert any("data changed" in error.value.lower() for error in app.error)
    assert store_path.read_bytes() == external
    click(app, "Cancel deletion")
    open_module_editor(app, sn)
    click(app, "Delete module")
    assert app.text_input[0].value == ""
    app.text_input[0].set_value(sn)
    click(app, "Confirm deletion")
    after = load_store(store_path)
    assert after["modules"] == {}
    assert after["deleted_modules"][0]["record"]["measurements"]["BATCH"] == "EXTERNAL"
    assert app.multiselect[0].options == [] and app.multiselect[0].value == []
    assert not app.text_input
    assert any("Deleted" in notice.value and sn in notice.value for notice in app.success)
    click(app, "Overview")
    assert any("No modules in data/data.csv" in notice.value for notice in app.info)


def test_batch_edit_excludes_hidden_modules_and_filter_change_cancels():
    app = AppTest.from_file("app.py").run(timeout=30)
    click(app, "Module Info")
    app.multiselect[0].set_value(app.multiselect[0].options).run(timeout=30)
    status_button = next(button for button in app.button if button.label.startswith("GOOD ·"))
    click(app, status_button.label)
    visible = [sn for sn in app.multiselect[0].options if any(sn in panel.label for panel in app.expander)]
    assert 2 <= len(visible) < len(app.multiselect[0].value)
    click(app, "Edit selected modules")
    assert app.session_state["module_batch_edit"]["sns"] == visible
    click(app, "Review batch deletion")
    click(app, status_button.label)
    assert "module_batch_edit" not in app.session_state and "module_batch_delete" not in app.session_state


def test_batch_delete_requires_selection_edit_review_and_confirmation(tmp_path):
    from metrology.import_store import empty_module_data, import_records, load_store, save_module_details
    from metrology.txt_import import preview_txt_files
    from tests.test_txt_import import sample_txt

    root = Path(__file__).resolve().parents[1]
    path = tmp_path / "data" / "imported" / "modules.json"
    records, _ = preview_txt_files([(f"T100000{i}.TXT", sample_txt().encode()) for i in range(1, 4)])
    base = empty_module_data()
    import_records(path, records, base, expected_revision=0)
    sns = [record["measurements"]["SERIAL_NUMBER"] for record in records]
    data_path, _ = seed_workspace_csv(path)
    code = app_code(path)
    app = AppTest.from_string(code).run(timeout=30)
    click(app, "Module Info")
    assert next(button for button in app.button if button.label == "Edit selected modules").disabled
    assert not any("deletion" in button.label.lower() for button in app.button)
    app.multiselect[0].set_value(sns[:2]).run(timeout=30)
    click(app, "Edit selected modules")
    assert app.session_state["module_batch_edit"]["sns"] == sns[:2]
    assert sns[0] in app.code[0].value and sns[1] in app.code[0].value and sns[2] not in app.code[0].value
    assert not any(button.label == "Confirm batch deletion" for button in app.button)
    click(app, "Review batch deletion")
    before = path.read_bytes()
    click(app, "Confirm batch deletion")
    assert any("Type DELETE 2 exactly" in error.value for error in app.error)
    assert path.read_bytes() == before
    click(app, "Cancel batch edit")
    assert "module_batch_delete" not in app.session_state and path.read_bytes() == before
    click(app, "Edit selected modules")
    click(app, "Review batch deletion")
    app.multiselect[0].set_value(sns[1:]).run(timeout=30)
    assert "module_batch_edit" not in app.session_state and "module_batch_delete" not in app.session_state
    click(app, "Edit selected modules")
    click(app, "Overview")
    assert "module_batch_edit" not in app.session_state
    click(app, "Module Info")
    app.multiselect[0].set_value(sns[:2]).run(timeout=30)
    click(app, "Edit selected modules")
    record = load_store(path)["modules"][sns[0]]
    save_module_details(path, sns[0], base, {"BATCH": "EXTERNAL"}, record["parttree"], expected_revision=1)
    update_csv(data_path, sns[0], BATCH="EXTERNAL")
    external = path.read_bytes()
    click(app, "Review batch deletion")
    app.text_input[0].set_value("DELETE 2")
    click(app, "Confirm batch deletion")
    assert any("data changed" in error.value.lower() for error in app.error)
    assert path.read_bytes() == external
    click(app, "Cancel batch edit")
    click(app, "Edit selected modules")
    click(app, "Review batch deletion")
    assert app.text_input[0].value == ""
    app.text_input[0].set_value("DELETE 2")
    click(app, "Confirm batch deletion")
    after = load_store(path)
    assert list(after["modules"]) == sns[2:]
    assert [record["serial_number"] for record in after["deleted_modules"]] == sns[:2]
    assert after["revision"] == 3
    assert not app.text_input and app.multiselect[0].value == []
    assert app.multiselect[0].options == sns[2:]
    assert "module_batch_edit" not in app.session_state and "module_batch_delete" not in app.session_state


@pytest.mark.parametrize("filename,manual", [
    ("T1000001.TXT", {"GLUE_WB": False, "MODULE_WEIGHT": 0}),
    ("T1000002.TXT", {}),
    ("T1000003.TXT", {"GLUE_WB": True, "GLUE_SIDE": True, "GLUE_HV": True,
                        "MODULE_FLEX_OVERHANGS_SENSOR": True}),
])
def test_edit_form_prefills_txt_and_manual_values_together(tmp_path, filename, manual):
    import pandas as pd
    from metrology.import_store import empty_module_data, import_records, load_store, save_module_details
    from metrology.txt_import import preview_txt_files, TXT_FIELDS
    from tests.test_txt_import import sample_txt

    root = Path(__file__).resolve().parents[1]
    store_path = tmp_path / "data" / "imported" / "modules.json"
    records, _ = preview_txt_files([(filename, sample_txt().encode())])
    base = empty_module_data()
    import_records(store_path, records, base, expected_revision=0)
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    record = load_store(store_path)["modules"][sn]
    save_module_details(store_path, sn, base, manual, record["parttree"], expected_revision=1)
    before = load_store(store_path)
    seed_workspace_csv(store_path)
    code = app_code(store_path)
    app = AppTest.from_string(code).run(timeout=30)
    click(app, "Module Info")
    open_module_editor(app, sn)
    inputs = {widget.label: widget for widget in app.text_input}
    default_false = {"GLUE_WB", "GLUE_SIDE", "GLUE_HV", "MODULE_FLEX_OVERHANGS_SENSOR"}
    for field, value in before["modules"][sn]["measurements"].items():
        expected = ("False" if field in default_false else "") if pd.isna(value) else str(value)
        assert inputs[field].value == expected
        assert inputs[field].disabled == (field in TXT_FIELDS or field == "SERIAL_NUMBER")
    assert load_store(store_path) == before  # Entering edit never fills missing values implicitly.
    expected_flags = {field: inputs[field].value for field in default_false}
    inputs["GLUE_SIDE"].set_value("False")
    click(app, "Save module metadata")
    after = load_store(store_path)["modules"][sn]["measurements"]
    assert after["GLUE_SIDE"] == "False"
    for field in default_false - {"GLUE_SIDE"}:
        assert after[field] == expected_flags[field]
    assert all(after[field] == before["modules"][sn]["measurements"][field] for field in TXT_FIELDS)
    open_module_editor(app, sn)
    assert next(widget for widget in app.text_input if widget.label == "GLUE_SIDE").value == "False"


def test_edit_inspection_defaults_preserve_existing_values_and_other_missing_fields():
    import pandas as pd
    from db_ui import DEFAULT_FALSE_FIELDS, edit_field_value

    for field in DEFAULT_FALSE_FIELDS:
        for missing in [None, pd.NA, float("nan"), "", "  "]:
            assert edit_field_value(field, missing) == "False"
        for existing in [True, False, "True", "False", "T", "F", 0, 1]:
            assert edit_field_value(field, existing) == str(existing)
    for field in ["WB_FAILED", "WB_REWORK", "MODULE_WEIGHT", "MODULE_WIDTH"]:
        assert edit_field_value(field, None) == ""
        assert edit_field_value(field, 0) == "0"


def test_inline_edit_rejects_stale_revision_without_overwriting(tmp_path):
    from metrology.import_store import empty_module_data, import_records, load_store, save_module_details
    from metrology.txt_import import preview_txt_files, TXT_FIELDS
    from tests.test_txt_import import sample_txt

    root = Path(__file__).resolve().parents[1]
    store_path = tmp_path / "data" / "imported" / "modules.json"
    records, _ = preview_txt_files([("P1000099.TXT", sample_txt().encode())])
    base = empty_module_data()
    import_records(store_path, records, base, expected_revision=0)
    sn = records[0]["measurements"]["SERIAL_NUMBER"]
    before = load_store(store_path)["modules"][sn]
    data_path, _ = seed_workspace_csv(store_path)
    code = app_code(store_path)
    app = AppTest.from_string(code).run(timeout=30)
    click(app, "Module Info")
    open_module_editor(app, sn)
    app.text_input[0].set_value("STALE-HYBRID")
    save_module_details(store_path, sn, base, {"BATCH": "EXTERNAL"}, before["parttree"], expected_revision=1)
    update_csv(data_path, sn, BATCH="EXTERNAL")
    external = load_store(store_path)
    click(app, "Save module metadata")
    assert any("data changed in another session" in item.value.lower() for item in app.error), {
        "errors": [item.value for item in app.error],
        "editor_open": "module_edit" in app.session_state,
        "buttons": [button.label for button in app.button],
    }
    after = load_store(store_path)
    assert after["revision"] == 2
    assert after["modules"][sn]["measurements"]["BATCH"] == "EXTERNAL"
    assert after == external
    assert all(after["modules"][sn]["measurements"][field] == before["measurements"][field] for field in TXT_FIELDS)
    click(app, "Cancel")
    row = next(item for item in app.expander if sn in item.label)
    assert row.dataframe[0].value.set_index("FIELD").loc["BATCH", "VALUE"] == "EXTERNAL"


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
