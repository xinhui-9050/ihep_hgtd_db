"""Small regression tests for the refactored ownership and snapshot boundaries."""
import ast
from copy import deepcopy
from pathlib import Path

from metrology.module_metadata import editable_module_fields
from metrology.txt_import import TXT_FIELDS, template_fields
from frontend import state


def test_editable_fields_are_shared_and_exclude_txt_measurements():
    fields = editable_module_fields()
    expected = (set(template_fields("module_qf_measurement_template.csv"))
                - set(TXT_FIELDS) - {"SERIAL_NUMBER"}) | {"BATCH", "GLUE_WEIGHT", "ASSEMBLY_DATE"}
    assert set(fields) == expected
    assert not set(fields).intersection(TXT_FIELDS)
    fields.append("UNTRUSTED")
    assert "UNTRUSTED" not in editable_module_fields()


def test_edit_snapshots_are_independent_and_switching_clears_other_actions(monkeypatch):
    session = {}
    monkeypatch.setattr(state.st, "session_state", session)
    record = {"measurements": {"BATCH": "original"}, "parttree": [{"child_serial_number": "HYBRID"}]}
    store = {"revision": 4, "modules": {"SN1": record},
             "_workspace": {"hashes": {"data": "original-csv", "parttree": "original-tree"}}}
    state.begin_module_edit("SN1", store)
    first = deepcopy(session["module_edit"])
    record["measurements"]["BATCH"] = "changed"
    record["parttree"][0]["child_serial_number"] = "changed"
    store["_workspace"]["hashes"]["data"] = "changed-csv"
    assert session["module_edit"] == first
    state.begin_module_delete("SN1", {"revision": first["revision"], "_workspace": first["workspace"]})
    assert "module_edit" not in session
    assert session["module_delete"]["revision"] == 4
    assert session["module_delete"]["workspace"]["hashes"]["data"] == "original-csv"
    sns = ["SN1", "SN2"]
    state.begin_batch_edit(sns, store)
    sns.append("SN3")
    assert "module_delete" not in session
    assert session["module_batch_edit"]["sns"] == ["SN1", "SN2"]
    state.begin_batch_delete()
    session["module_batch_edit"]["sns"].append("SN4")
    assert session["module_batch_delete"]["sns"] == ["SN1", "SN2"]
    state.navigate("Overview")
    assert set(session) == {"module_edit_generation", "navigation_page"}
    state.begin_module_edit("SN1", store)
    assert session["module_edit"]["key"] != first["key"]
    state.toggle_status_filter("BAD")
    assert "module_edit" not in session and session["module_status_filter"] == "BAD"
    state.toggle_status_filter("BAD")
    assert session["module_status_filter"] is None


def test_reload_discards_stale_file_snapshots_and_preserves_selection(monkeypatch):
    session = {"module_edit": {}, "module_delete": {}, "module_batch_edit": {},
               "module_batch_delete": {}, "txt_preview": [], "txt_preview_workspace": {},
               "parttree_preview": {}, "db_action": "parttree",
               "selected_serial_numbers": ["SN1"], "navigation_page": "Module Info"}
    monkeypatch.setattr(state.st, "session_state", session)
    state.reload_data()
    assert session == {"selected_serial_numbers": ["SN1"], "navigation_page": "Module Info"}


def test_compatibility_imports_reference_the_owning_modules():
    import db_ui
    from metrology import module_metadata
    from frontend import editor, transfers

    assert db_ui.render_inline_module_editor is editor.render_inline_module_editor
    assert db_ui.render_db_actions is transfers.render_db_actions
    assert db_ui.cancel_module_edit is state.cancel_module_edit
    assert db_ui.component_bindings is module_metadata.component_bindings


def test_backend_does_not_import_frontend_and_pages_do_not_import_entrypoint():
    root = Path(__file__).resolve().parents[1]
    for path in (root / "metrology").glob("*.py"):
        imports = []
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").split(".")[0])
        assert not set(imports).intersection({"streamlit", "frontend", "app", "db_ui"}), path
    tree = ast.parse((root / "frontend/pages.py").read_text())
    assert not any(isinstance(node, ast.Name) and node.id in {"ROOT", "READ_ONLY", "IMPORT_STORE_PATH"}
                   for node in ast.walk(tree))
