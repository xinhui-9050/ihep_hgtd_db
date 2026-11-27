from __future__ import annotations

from pathlib import Path

import streamlit as st

from metrology.import_store import confirmed_module_data, empty_module_data, load_store
from metrology.workspace import load_workspace, workspace_data
from metrology.module_query import search_modules, sort_modules_by_serial_number
from metrology.specifications import load_loading_specs, load_spec_column_bindings
from frontend.pages import render_module_information_page, render_overview_page
from frontend.state import cancel_module_edit, navigate
from frontend.transfers import render_db_actions


ROOT = Path(__file__).parent
READ_ONLY = globals().get("READ_ONLY", False)
IMPORT_STORE_PATH = (ROOT / "sharing" / "modules.json" if READ_ONLY
                     else ROOT / "data" / "imported" / "modules.json")

st.set_page_config(
    page_title="HGTD Metrology", page_icon="📐", layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown("<style>" + (ROOT / "ui.css").read_text() + "</style>", unsafe_allow_html=True)


try:
    if READ_ONLY and not IMPORT_STORE_PATH.is_file():
        raise ValueError("Demo snapshot is missing. Rebuild the sharing bundle.")
    base_df = empty_module_data()
    import_store = (load_store(IMPORT_STORE_PATH) if READ_ONLY
                    else load_workspace(IMPORT_STORE_PATH))
    df = confirmed_module_data(import_store) if READ_ONLY else workspace_data(import_store)
    loading_specifications = load_loading_specs()
    load_spec_column_bindings(spec_names=loading_specifications["loading"], csv_columns=df.columns)
except (OSError, ValueError) as error:
    st.error(str(error))
    st.stop()

st.title("HGTD Metrology")
if READ_ONLY:
    cancel_module_edit()
    st.session_state.pop("db_action", None)
    st.session_state.pop("txt_preview", None)
    st.caption(f"Read-only demonstration · {len(df)} modules · snapshot revision {import_store['revision']} · not connected to the live DB")
if "navigation_page" not in st.session_state:
    st.session_state["navigation_page"] = "Overview"

# Keep this widget's state when Overview does not render the selector.
if "selected_serial_numbers" in st.session_state:
    available = set(df["SERIAL_NUMBER"].astype(str))
    st.session_state["selected_serial_numbers"] = [
        sn for sn in st.session_state["selected_serial_numbers"] if sn in available
    ]
selected = []
if st.session_state["navigation_page"] == "Module Info":
    sorted_modules = sort_modules_by_serial_number(df)
    selected = st.multiselect(
        "Module SN", options=sorted_modules["SERIAL_NUMBER"].astype(str).drop_duplicates().tolist(),
        placeholder="Search SNs · empty means all",
        key="selected_serial_numbers",
        on_change=cancel_module_edit,
    )
    if READ_ONLY:
        st.caption("Select modules to filter. Expand a module row for measurements and checks. Empty selection shows all modules.")
    else:
        st.caption("Select modules to filter or export. Expand a module row to edit its information. Empty selection shows all modules.")


with st.sidebar:
    st.header("HGTD DB")
    st.caption("MODULE METROLOGY")
    st.caption(f"{len(df)} modules · {'saved snapshot' if READ_ONLY else 'data/data.csv'}")
    for label, icon in [("Overview", ":material/dashboard:"), ("Module Info", ":material/view_list:")]:
        st.button(label, icon=icon, width="stretch",
                  type="primary" if st.session_state["navigation_page"] == label else "secondary",
                  on_click=navigate, args=(label,))
    st.divider()

try:
    if not READ_ONLY:
        render_db_actions(base_df, df, import_store, IMPORT_STORE_PATH, ROOT / "input",
                          selected, sidebar=True)
    shown = search_modules(df, module_ids=selected) if selected else df
    shown = sort_modules_by_serial_number(shown)
    if st.session_state["navigation_page"] == "Overview":
        render_overview_page(df)
    else:
        render_module_information_page(
            shown, base_df=base_df, import_store=import_store, store_path=IMPORT_STORE_PATH,
            loading_specifications=loading_specifications, read_only=READ_ONLY)
except (ValueError, OSError) as error:
    st.error(str(error))
