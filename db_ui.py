"""Thin Streamlit controls for the deterministic DB maintenance backend."""
from pathlib import Path
from copy import deepcopy

import pandas as pd
import streamlit as st

from metrology.import_store import (
    DEFAULT_FALSE_FIELDS, apply_inspection_defaults,
    default_parttree, export_module_qf, export_parttree, import_records,
    save_module_details,
)
from metrology.txt_import import (
    TXT_FIELDS, preview_input_directory, preview_txt_files, template_fields,
)


def edit_field_value(field, value):
    """Display the same inspection defaults used by DB reads and writes."""
    if field in DEFAULT_FALSE_FIELDS:
        value = apply_inspection_defaults({field: value})[field]
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return ""
    return str(value)


def render_import_panel(base, store, store_path, input_path):
    st.subheader("TXT import")
    st.caption("TXT → template preview → confirm import → DB. input/ includes subfolders. "
               "Only confirmed imports are displayed; legacy data/data.csv is not used.")
    uploaded = st.file_uploader("Metrology TXT files", type=["txt"], accept_multiple_files=True)
    upload_button, folder_button = st.columns(2)
    preview = None
    if upload_button.button("Preview uploaded TXT"):
        preview = preview_txt_files([(item.name, item.getvalue()) for item in uploaded])
    if folder_button.button("Read input/ TXT"):
        try:
            preview = preview_input_directory(input_path)
        except (ValueError, OSError) as error:
            st.error(str(error))
    if preview is not None:
        st.session_state["txt_preview"] = preview
        st.session_state["txt_preview_revision"] = store["revision"]
        st.session_state["txt_preview_number"] = st.session_state.get("txt_preview_number", 0) + 1
    if "txt_preview" in st.session_state:
        records, errors = st.session_state["txt_preview"]
        if errors:
            st.warning(f"{len(errors)} invalid files skipped.")
            with st.expander("Import error details"):
                st.dataframe(pd.DataFrame(errors), hide_index=True)
        if records:
            summary = [{"Import": True, "File": record["source"].get("relative_path", record["source"]["filename"]),
                        "Module SN": record["measurements"]["SERIAL_NUMBER"], "Batch": ""}
                       for record in records]
            edited = st.data_editor(pd.DataFrame(summary), hide_index=True,
                                    disabled=["File"],
                                    key=f"txt_identity_{st.session_state['txt_preview_number']}")
            st.caption("Uncheck unwanted versions. Unknown filenames require a manual Module SN.")
            with st.expander("Converted measurements (template fields + internal ASIC_GAP)"):
                st.dataframe(pd.DataFrame([record["measurements"] for record in records]), hide_index=True)
            replace = st.checkbox("Replace existing TXT measurements (keep manual fields and parttree)")
            if st.button("Import confirmed TXT"):
                try:
                    incoming = []
                    for index, row in edited.iterrows():
                        if row["Import"]:
                            record = records[index]
                            incoming.append({**record, "measurements": {
                                **record["measurements"], "SERIAL_NUMBER": row["Module SN"]},
                                "batch": row["Batch"]})
                    import_records(store_path, incoming, base, overwrite=replace,
                                   expected_revision=st.session_state["txt_preview_revision"])
                    del st.session_state["txt_preview"]
                    st.session_state.pop("db_action", None)
                    st.session_state["db_notice"] = f"Imported {len(incoming)} modules."
                    st.rerun()
                except (ValueError, OSError) as error:
                    st.error(str(error))
        else:
            st.info("No valid TXT files to import.")



def component_bindings(tree: list[dict], sn: str) -> list[dict]:
    """Map the compact editor to existing rows without hiding custom relations."""
    bindings = []
    for kind, position, label in [
        ("Hybrid", "HV", "HV Hybrid SN"),
        ("Hybrid", "LV", "LV Hybrid SN"),
        ("Module_flex", "", "Flex SN"),
    ]:
        indices = [
            index for index, row in enumerate(tree)
            if row.get("parent_kind_of_part") == "Module"
            and row.get("parent_serial_number") == sn
            and row.get("child_kind_of_part") == kind
            and (row.get("position") or "") == position
        ]
        bindings.append({"label": label, "indices": indices,
                         "kind": kind, "position": position})
    return bindings


def update_component_inputs(tree, sn, bindings, values):
    """Apply displayed SN inputs only; preserve every other parttree row."""
    updated = [dict(row) for row in tree]
    for binding in bindings:
        indices = binding["indices"]
        if len(indices) > 1:
            continue  # Ambiguous relations require the advanced editor.
        value = values[binding["label"]].strip()
        if indices:
            previous = tree[indices[0]].get("child_serial_number")
            if previous and value != previous and any(
                row.get("parent_serial_number") == previous for row in tree
            ):
                raise ValueError(
                    f"{previous} has child relations. Update its SN and parent links "
                    "together in the advanced parttree editor."
                )
            updated[indices[0]]["child_serial_number"] = value
        elif value:
            updated.append({
                "parent_kind_of_part": "Module", "parent_serial_number": sn,
                "child_kind_of_part": binding["kind"], "child_serial_number": value,
                "position": binding["position"],
            })
    return updated


def cancel_module_edit():
    st.session_state.pop("module_edit", None)


def begin_module_edit(sn, store):
    generation = st.session_state.get("module_edit_generation", 0) + 1
    st.session_state["module_edit_generation"] = generation
    st.session_state["module_edit"] = {
        "sn": sn, "revision": store["revision"],
        "record": deepcopy(store["modules"][sn]),
        "key": f"{sn}_{store['revision']}_{generation}",
    }


def render_inline_module_editor(base, store, store_path, sn):
    """Edit only this expanded row, using a snapshot for stale-save protection."""
    edit = st.session_state.get("module_edit")
    active = edit is not None and edit["sn"] == sn
    _, action = st.columns([4, 1])
    if not active:
        action.button("Edit info", key=f"edit_info_{sn}", width="stretch",
                      disabled=edit is not None, on_click=begin_module_edit, args=(sn, store))
        return False
    action.button("Cancel", key=f"cancel_edit_{sn}", width="stretch", on_click=cancel_module_edit)
    st.caption("TXT measurements are read-only; reimport TXT to correct them. "
               "Unsaved edits are discarded when cancelling, collapsing this row or leaving the view.")
    snapshot = {"revision": edit["revision"], "modules": {sn: edit["record"]}}
    render_edit_panel(base, pd.DataFrame([edit["record"]["measurements"]]),
                      snapshot, store_path, sn, editor_key=edit["key"])
    return True


def render_edit_panel(base, df, store, store_path, sn, *, editor_key):
    record = store["modules"].get(sn)
    tree = record["parttree"] if record else default_parttree(sn)
    revision = store["revision"]
    bindings = component_bindings(tree, sn)
    module = df.loc[df["SERIAL_NUMBER"] == sn].iloc[0]
    manual_fields = ["BATCH"] + [
        field for field in template_fields("module_qf_measurement_template.csv")
        if field not in TXT_FIELDS and field != "SERIAL_NUMBER"
    ] + ["GLUE_WEIGHT"]
    leading = ["SERIAL_NUMBER", "BATCH", "MODULE_WIDTH", "MODULE_LENGTH", "ASIC_GAP"]
    fields = list(dict.fromkeys(leading + list(module.index) + manual_fields))

    with st.form(f"db_details_{editor_key}"):
        entered = {}
        for column, binding in zip(st.columns(3), bindings):
            indices = binding["indices"]
            initial = (tree[indices[0]].get("child_serial_number") or "") if len(indices) == 1 else ""
            entered[binding["label"]] = column.text_input(
                binding["label"], value=initial, disabled=len(indices) > 1,
                key=f"component_{binding['label']}_{editor_key}",
            )
        if any(len(binding["indices"]) > 1 for binding in bindings):
            st.warning("Duplicate component positions: use the advanced parttree editor.")
        st.caption("Existing values are prefilled below; blank means missing. "
                   "GLUE_WB, GLUE_SIDE, GLUE_HV and MODULE_FLEX_OVERHANGS_SENSOR default to False when missing. "
                   "TXT measurements and module SN are read-only. "
                   "Booleans: T/F, True/False or 0/1. Weights: mg; pull force: g.")
        manual = {}
        with st.container(border=True):
            field_header, value_header = st.columns([2, 3])
            field_header.markdown("**FIELD**")
            value_header.markdown("**VALUE**")
            for field in fields:
                value = module.get(field)
                field_column, value_column = st.columns([2, 3], vertical_alignment="center")
                field_column.text(field)
                entered_value = value_column.text_input(
                    field, value=edit_field_value(field, value),
                    disabled=field not in manual_fields, label_visibility="collapsed",
                    key=f"field_{field}_{editor_key}",
                )
                if field in manual_fields:
                    manual[field] = entered_value
        if st.form_submit_button("Save module metadata"):
            try:
                updated = update_component_inputs(tree, sn, bindings, entered)
                save_module_details(
                    store_path, sn, base, manual,
                    updated, expected_revision=revision,
                )
                st.session_state["db_notice"] = f"Saved metadata for {sn}."
                cancel_module_edit()
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))

    with st.expander("Advanced parttree editor"):
        st.caption("Add or edit Hybrid, Sensor, Module_flex and ASIC relations here. "
                   "Save this table separately from the basic fields above.")
        with st.form(f"advanced_parttree_{editor_key}"):
            edited_tree = st.data_editor(
                pd.DataFrame(tree, columns=template_fields("parttree.csv")).fillna(""),
                num_rows="dynamic", hide_index=True, key=f"parttree_{editor_key}",
            )
            if st.form_submit_button("Save parttree"):
                try:
                    save_module_details(store_path, sn, base, {}, edited_tree.to_dict("records"),
                                        expected_revision=revision)
                    st.session_state["db_notice"] = f"Saved parttree for {sn}."
                    cancel_module_edit()
                    st.rerun()
                except (ValueError, OSError) as error:
                    st.error(str(error))
    if record and record.get("source"):
        with st.expander("TXT source"):
            st.json(record["source"])


def render_export_panel(df, store, selected):
    st.subheader("Export selected modules")
    st.caption(f"{len(selected)} modules · saved data only · template column order")
    subset = df.set_index("SERIAL_NUMBER", drop=False).loc[selected].reset_index(drop=True)
    try:
        st.download_button("Download module_qf", export_module_qf(subset),
                           "module_qf.csv", mime="text/csv")
    except ValueError as error:
        st.error(str(error))
    try:
        tree_csv, warnings = export_parttree(store, selected)
        if warnings:
            st.warning(f"{len(warnings)} parttree issues; affected rows are excluded from export.")
            with st.expander("Parttree export details"):
                st.dataframe(pd.DataFrame({"Issue": warnings}), hide_index=True)
        st.download_button("Download parttree", tree_csv, "parttree.csv", mime="text/csv")
    except ValueError as error:
        st.error(str(error))


def render_db_actions(base: pd.DataFrame, df: pd.DataFrame, store: dict,
                      store_path: Path, input_path: Path, selected: list[str],
                      *, sidebar: bool = False) -> None:
    notice = st.session_state.pop("db_notice", None)
    if notice:
        st.success(notice)
    for column, label, action in zip(
        [st.sidebar] * 2 if sidebar else st.columns(2),
        ["Import TXT", "Export"], ["import", "export"]
    ):
        if column.button(label, disabled=action != "import" and not selected, width="stretch"):
            st.session_state["db_action"] = action
    action = st.session_state.get("db_action")
    if action not in {"import", "export"}:
        st.session_state.pop("db_action", None)
        return
    if action == "export" and not selected:
        st.session_state.pop("db_action", None)
        return
    if st.button("Close panel"):
        st.session_state.pop("db_action", None)
        st.session_state.pop("txt_preview", None)
        st.rerun()
    with st.container(border=True):
        if action == "import":
            render_import_panel(base, store, store_path, input_path)
        elif action == "export":
            render_export_panel(df, store, selected)
