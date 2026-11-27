"""Inline metadata forms and guarded single/batch deletion controls."""
import pandas as pd
import streamlit as st

from metrology.import_store import (
    DEFAULT_FALSE_FIELDS, apply_inspection_defaults, default_parttree,
)
from metrology.workspace import delete_imported_module, delete_imported_modules, save_module_details
from metrology.module_metadata import component_bindings, editable_module_fields, update_component_inputs
from metrology.txt_import import template_fields
from frontend.state import (
    begin_batch_delete, begin_batch_edit, begin_module_delete, begin_module_edit, cancel_module_edit,
)


def edit_field_value(field, value):
    """Display the same inspection defaults used by DB reads and writes."""
    if field in DEFAULT_FALSE_FIELDS:
        value = apply_inspection_defaults({field: value})[field]
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return ""
    return str(value)



def _render_delete_confirmation(pending, store_path, panel, *, batch=False):
    """One confirmation/write/cleanup flow; retain the two existing confirmations."""
    sns = pending["sns"] if batch else [pending["sn"]]
    description = f"{len(sns)} modules: {', '.join(sns)}" if batch else sns[0]
    st.warning(f"Delete {description}? Its measurements, manual metadata and parttree "
               "will be removed from the active DB and archived in modules.json → deleted_modules. "
               "Original TXT files are kept. Unsaved confirmation is cancelled when leaving this view.")
    if not batch:
        st.button("Cancel deletion", key=f"cancel_delete_{sns[0]}", on_click=cancel_module_edit)
    phrase = f"DELETE {len(sns)}" if batch else sns[0]
    form_key = f"delete_{pending['key']}" if batch else f"delete_module_{pending['key']}"
    input_key = f"confirm_{pending['key']}" if batch else f"confirm_sn_{pending['key']}"
    label = f"Type {phrase} to confirm" if batch else "Type the full module SN to confirm"
    with st.form(form_key):
        confirmation = st.text_input(label, key=input_key)
        if st.form_submit_button("Confirm batch deletion" if batch else "Confirm deletion", type="primary"):
            try:
                if batch:
                    if confirmation != phrase:
                        raise ValueError(f"Type {phrase} exactly to confirm deletion")
                    delete_imported_modules(store_path, sns, confirmed_sns=sns,
                                            expected_revision=pending["revision"],
                                            workspace=pending.get("workspace"))
                else:
                    delete_imported_module(store_path, sns[0], confirmed_sn=confirmation,
                                           expected_revision=pending["revision"],
                                           workspace=pending.get("workspace"))
                st.session_state["db_notice"] = (
                    f"Deleted {description} from the active DB. Complete records are archived in "
                    "modules.json → deleted_modules; original TXT files are unchanged.")
                cancel_module_edit()
                st.session_state["module_status_filter"] = None
                panel.empty()
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))


def render_batch_module_editor(store, store_path, selected):
    """Batch maintenance only for explicit, currently visible SN selections."""
    edit = st.session_state.get("module_batch_edit")
    if edit and edit["sns"] != selected:
        cancel_module_edit()
        edit = None
    if edit is None:
        st.button("Edit selected modules", disabled=len(selected) < 2
                  or "module_edit" in st.session_state or "module_delete" in st.session_state,
                  help="Select at least two SNs above. Only selected modules visible under the current status filter are included.",
                  on_click=begin_batch_edit, args=(selected, store))
        return
    panel = st.empty()
    with panel.container():
        st.button("Cancel batch edit", on_click=cancel_module_edit)
        st.caption(f"{len(edit['sns'])} selected modules · batch maintenance")
        st.code("\n".join(edit["sns"]), language=None)
        pending = st.session_state.get("module_batch_delete")
        if pending is None:
            with st.expander("Delete selected modules"):
                st.caption("Removes only the listed modules from the active DB. Original TXT files are kept.")
                st.button("Review batch deletion", on_click=begin_batch_delete)
            return
        _render_delete_confirmation(pending, store_path, panel, batch=True)


def render_inline_module_editor(base, store, store_path, sn):
    """Edit only this expanded row, using a snapshot for stale-save protection."""
    edit = st.session_state.get("module_edit")
    pending = st.session_state.get("module_delete")
    if pending is not None and pending["sn"] == sn:
        confirmation_panel = st.empty()
        with confirmation_panel.container():
            _render_delete_confirmation(pending, store_path, confirmation_panel)
        return False
    active = edit is not None and edit["sn"] == sn
    _, action = st.columns([4, 1])
    if not active:
        action.button("Edit info", key=f"edit_info_{sn}", width="stretch",
                      disabled=edit is not None or pending is not None or "module_batch_edit" in st.session_state,
                      on_click=begin_module_edit, args=(sn, store))
        return False
    action.button("Cancel", key=f"cancel_edit_{sn}", width="stretch", on_click=cancel_module_edit)
    st.caption("Measurements are read-only here; edit data/data.csv or reimport TXT to correct them. "
               "Unsaved edits are discarded when cancelling, collapsing this row or leaving the view.")
    snapshot = {"revision": edit["revision"], "modules": {sn: edit["record"]},
                "_workspace": edit.get("workspace")}
    render_edit_panel(base, pd.DataFrame([edit["record"]["measurements"]]),
                      snapshot, store_path, sn, editor_key=edit["key"])
    with st.expander("Delete this module"):
        st.caption("Deletion discards unsaved edits. You must confirm the full SN before anything is removed.")
        st.button("Delete module", key=f"delete_module_{sn}",
                  on_click=begin_module_delete, args=(sn, snapshot))
    return True


def render_edit_panel(base, df, store, store_path, sn, *, editor_key):
    record = store["modules"].get(sn)
    tree = record["parttree"] if record else default_parttree(sn)
    revision = store["revision"]
    bindings = component_bindings(tree, sn)
    module = df.loc[df["SERIAL_NUMBER"] == sn].iloc[0]
    manual_fields = editable_module_fields()
    leading = ["SERIAL_NUMBER", "BATCH", "ASSEMBLY_DATE", "MODULE_WIDTH", "MODULE_LENGTH", "ASIC_GAP"]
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
                   "Assembly date: YYYY-MM-DD, or blank if unknown. "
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
                    placeholder="YYYY-MM-DD" if field == "ASSEMBLY_DATE" else None,
                    key=f"field_{field}_{editor_key}",
                )
                if field in manual_fields:
                    manual[field] = entered_value
        if st.form_submit_button("Save module metadata"):
            try:
                updated = update_component_inputs(tree, sn, bindings, entered)
                save_module_details(
                    store_path, sn, base, manual,
                    updated, expected_revision=revision, workspace=store.get("_workspace"),
                )
                st.session_state["db_notice"] = f"Saved metadata for {sn}."
                cancel_module_edit()
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))

    with st.expander("Advanced parttree editor"):
        st.caption("Add or edit Hybrid, Sensor, Module_flex and ASIC relations here. "
                   "Save this table to data/parttree.csv separately from the basic fields above.")
        with st.form(f"advanced_parttree_{editor_key}"):
            edited_tree = st.data_editor(
                pd.DataFrame(tree, columns=template_fields("parttree.csv")).fillna(""),
                num_rows="dynamic", hide_index=True, key=f"parttree_{editor_key}",
            )
            if st.form_submit_button("Save parttree"):
                try:
                    save_module_details(store_path, sn, base, {}, edited_tree.to_dict("records"),
                                        expected_revision=revision, workspace=store.get("_workspace"))
                    st.session_state["db_notice"] = f"Saved parttree for {sn}."
                    cancel_module_edit()
                    st.rerun()
                except (ValueError, OSError) as error:
                    st.error(str(error))
    if record and record.get("source"):
        with st.expander("Measurement source"):
            st.json(record["source"])
