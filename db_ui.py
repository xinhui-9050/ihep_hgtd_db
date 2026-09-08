"""Thin Streamlit controls for the deterministic DB maintenance backend."""
from pathlib import Path

import pandas as pd
import streamlit as st

from metrology.import_store import (
    default_parttree, export_module_qf, export_parttree, import_records,
    save_module_details,
)
from metrology.txt_import import (
    TXT_FIELDS, preview_input_directory, preview_txt_files, template_fields,
)


def render_import_panel(base, store, store_path, input_path):
    st.subheader("TXT import")
    st.caption("Preview → confirm Module SN → import. Conversion runs in the backend. "
               "The original data/data.csv is not overwritten.")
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
            summary = [{"Import": True, "File": record["source"]["filename"],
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


def render_edit_panel(base, df, store, store_path, selected):
    st.subheader("Edit module")
    sn = selected[0] if len(selected) == 1 else st.selectbox("Module to maintain", selected)
    st.caption(sn)
    record = store["modules"].get(sn)
    tree = record["parttree"] if record else default_parttree(sn)
    revision = store["revision"]
    bindings = component_bindings(tree, sn)
    module = df.loc[df["SERIAL_NUMBER"] == sn].iloc[0]
    manual_fields = ["BATCH"] + [
        field for field in template_fields("module_qf_measurement_template.csv")
        if field not in TXT_FIELDS and field != "SERIAL_NUMBER"
    ] + ["GLUE_WEIGHT"]
    current = [
        {"Field": field, "Value": "" if pd.isna(module.get(field)) else str(module[field])}
        for field in manual_fields
    ]

    with st.form(f"db_details_{sn}_{revision}"):
        entered = {}
        for column, binding in zip(st.columns(3), bindings):
            indices = binding["indices"]
            initial = (tree[indices[0]].get("child_serial_number") or "") if len(indices) == 1 else ""
            entered[binding["label"]] = column.text_input(
                binding["label"], value=initial, disabled=len(indices) > 1,
                key=f"component_{binding['label']}_{sn}_{revision}",
            )
        if any(len(binding["indices"]) > 1 for binding in bindings):
            st.warning("Duplicate component positions: use the advanced parttree editor.")
        with st.expander("Inspection, weights & other metadata"):
            st.caption("Blank remains UNKNOWN. Booleans: T/F or True/False. Weights: mg; pull force: g.")
            manual = st.data_editor(
                pd.DataFrame(current), disabled=["Field"], hide_index=True,
                key=f"manual_{sn}_{revision}",
            )
        if st.form_submit_button("Save module metadata"):
            try:
                updated = update_component_inputs(tree, sn, bindings, entered)
                save_module_details(
                    store_path, sn, base, dict(zip(manual["Field"], manual["Value"])),
                    updated, expected_revision=revision,
                )
                st.session_state["db_notice"] = f"Saved metadata for {sn}."
                st.session_state.pop("db_action", None)
                st.rerun()
            except (ValueError, OSError) as error:
                st.error(str(error))

    with st.expander("Advanced parttree editor"):
        st.caption("Add or edit Hybrid, Sensor, Module_flex and ASIC relations here. "
                   "Save this table separately from the basic fields above.")
        with st.form(f"advanced_parttree_{sn}_{revision}"):
            edited_tree = st.data_editor(
                pd.DataFrame(tree, columns=template_fields("parttree.csv")).fillna(""),
                num_rows="dynamic", hide_index=True, key=f"parttree_{sn}_{revision}",
            )
            if st.form_submit_button("Save parttree"):
                try:
                    save_module_details(store_path, sn, base, {}, edited_tree.to_dict("records"),
                                        expected_revision=revision)
                    st.session_state["db_notice"] = f"Saved parttree for {sn}."
                    st.session_state.pop("db_action", None)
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
                      store_path: Path, input_path: Path, selected: list[str]) -> None:
    notice = st.session_state.pop("db_notice", None)
    if notice:
        st.success(notice)
    for column, label, action in zip(
        st.columns(3), ["Import TXT", "Edit module", "Export"], ["import", "edit", "export"]
    ):
        if column.button(label, disabled=action != "import" and not selected):
            st.session_state["db_action"] = action
    action = st.session_state.get("db_action")
    if not action:
        return
    if action in {"edit", "export"} and not selected:
        st.session_state.pop("db_action", None)
        return
    if st.button("Close panel"):
        st.session_state.pop("db_action", None)
        st.session_state.pop("txt_preview", None)
        st.rerun()
    with st.container(border=True):
        if action == "import":
            render_import_panel(base, store, store_path, input_path)
        elif action == "edit":
            render_edit_panel(base, df, store, store_path, selected)
        elif action == "export":
            render_export_panel(df, store, selected)
