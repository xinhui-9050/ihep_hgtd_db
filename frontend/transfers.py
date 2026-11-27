"""Confirmed TXT/parttree imports and template export controls."""
from copy import deepcopy
import io
from pathlib import Path

import pandas as pd
import streamlit as st

from metrology.import_store import export_module_qf, export_parttree
from metrology.workspace import import_records, import_parttree
from metrology.txt_import import preview_input_directory, preview_txt_files
from frontend.state import reload_data


def render_import_panel(base, store, store_path, input_path):
    st.subheader("TXT import")
    st.caption("TXT → preview → confirm import → data/data.csv. input/ includes subfolders. "
               "Reimporting updates measurements while keeping manual information and component relationships.")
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
        st.session_state["txt_preview_workspace"] = deepcopy(store.get("_workspace"))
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
                                   expected_revision=st.session_state["txt_preview_revision"],
                                   workspace=st.session_state.get("txt_preview_workspace"))
                    del st.session_state["txt_preview"]
                    st.session_state.pop("db_action", None)
                    st.session_state["db_notice"] = f"Imported {len(incoming)} modules."
                    st.rerun()
                except (ValueError, OSError) as error:
                    st.error(str(error))
        else:
            st.info("No valid TXT files to import.")


def render_parttree_import_panel(store, store_path):
    st.subheader("Parttree import")
    st.caption("Preview component relationships, then save to data/parttree.csv. "
               "Module and component serial numbers link the levels of the tree.")
    uploaded = st.file_uploader("Component relationships CSV", type=["csv"])
    if st.button("Preview parttree"):
        st.session_state.pop("parttree_preview", None)
        if uploaded is None:
            st.info("Choose a parttree CSV file first.")
        else:
            try:
                content = uploaded.getvalue()
                frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
                st.session_state["parttree_preview"] = {
                    "content": content, "frame": frame,
                    "revision": store["revision"],
                    "workspace": deepcopy(store.get("_workspace")),
                }
            except (ValueError, UnicodeError) as error:
                st.error(str(error))
    preview = st.session_state.get("parttree_preview")
    if preview is None:
        return
    st.dataframe(preview["frame"], hide_index=True)
    replace = st.checkbox("Replace existing relationships for imported modules")
    if st.button("Import confirmed parttree"):
        try:
            import_parttree(store_path, preview["content"],
                            expected_revision=preview["revision"],
                            workspace=preview["workspace"], overwrite=replace)
            st.session_state.pop("parttree_preview", None)
            st.session_state.pop("db_action", None)
            st.session_state["db_notice"] = "Saved component relationships to data/parttree.csv."
            st.rerun()
        except (ValueError, OSError) as error:
            st.error(str(error))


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
        [st.sidebar] * 3 if sidebar else st.columns(3),
        ["Import TXT", "Import parttree", "Export"], ["import", "parttree", "export"]
    ):
        if column.button(label, disabled=action == "export" and not selected, width="stretch"):
            st.session_state["db_action"] = action
    controls = st.sidebar if sidebar else st
    controls.button("Reload data", on_click=reload_data, width="stretch",
                    help="Reload data/data.csv and data/parttree.csv; discard unsaved edits and import previews.")
    action = st.session_state.get("db_action")
    if action not in {"import", "parttree", "export"}:
        st.session_state.pop("db_action", None)
        return
    if action == "export" and not selected:
        st.session_state.pop("db_action", None)
        return
    if st.button("Close panel"):
        st.session_state.pop("db_action", None)
        st.session_state.pop("txt_preview", None)
        st.session_state.pop("parttree_preview", None)
        st.rerun()
    with st.container(border=True):
        if action == "import":
            render_import_panel(base, store, store_path, input_path)
        elif action == "parttree":
            render_parttree_import_panel(store, store_path)
        elif action == "export":
            render_export_panel(df, store, selected)
