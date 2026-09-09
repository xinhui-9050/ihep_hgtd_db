from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from db_ui import cancel_module_edit, render_db_actions, render_inline_module_editor
from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.import_store import confirmed_module_data, empty_module_data, load_store
from metrology.loading import build_module_detail_checks, classify_module_loading_status
from metrology.module_query import search_modules, sort_modules_by_serial_number
from metrology.plotting import (
    plot_asic_mf_edge_metrics,
    plot_batch_status_stacked,
    plot_dimension_histograms,
    plot_loading_status_pie,
    plot_module_dimensions,
    plot_module_length_histogram,
    plot_module_width_histogram,
)
from metrology.specifications import load_loading_specs, load_spec_column_bindings
from metrology.statistics import calculate_dimension_statistics
from tooling.presentation import format_pass_indicator
from ui_tables import module_row_label, styled_module_detail_table


ROOT = Path(__file__).parent
READ_ONLY = globals().get("READ_ONLY", False)
IMPORT_STORE_PATH = (ROOT / "sharing" / "modules.json" if READ_ONLY
                     else ROOT / "data" / "imported" / "modules.json")

st.set_page_config(
    page_title="HGTD Metrology", page_icon="📐", layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown("<style>" + (ROOT / "ui.css").read_text() + "</style>", unsafe_allow_html=True)


def build_asic_metrics_table(
    metrics: dict[str, dict[str, object]],
) -> pd.DataFrame:
    rows = []

    for serial_number, module_metrics in metrics.items():
        rows.append(
            {
                "SERIAL_NUMBER": serial_number,
                "BATCH": module_metrics["BATCH"],
                "HV_OUTER": module_metrics["HV"]["OUTER"],
                "HV_CENTER": module_metrics["HV"]["CENTER"],
                "HV_MEAN": module_metrics["HV"]["MEAN"],
                "HV_DIFFERENCE": module_metrics["HV"]["DIFFERENCE"],
                "LV_OUTER": module_metrics["LV"]["OUTER"],
                "LV_CENTER": module_metrics["LV"]["CENTER"],
                "LV_MEAN": module_metrics["LV"]["MEAN"],
                "LV_DIFFERENCE": module_metrics["LV"]["DIFFERENCE"],
            }
        )

    return pd.DataFrame(rows)


def build_loading_checks_table(
    checks: dict[str, dict[str, object]],
) -> pd.DataFrame:
    display_checks = {
        check_name: {
            **{
                name: value
                for name, value in check.items()
                if name != "VISIBLE"
            },
            "PASS": (
                format_pass_indicator(check.get("PASS"))
                if check.get("ENABLED", True)
                else "SKIPPED"
            ),
        }
        for check_name, check in checks.items()
        if check.get("VISIBLE", True)
    }
    return pd.DataFrame(display_checks).transpose().astype("string")


def build_loading_sections_table(
    sections: dict[str, dict[str, object]],
) -> pd.DataFrame:
    display_sections = {
        section_name: {
            criterion: (
                format_pass_indicator(value)
                if section.get("ENABLED", True)
                else "SKIPPED"
            )
            for criterion, value in section.items()
            if criterion != "ENABLED"
        }
        for section_name, section in sections.items()
    }
    return pd.DataFrame(display_sections).transpose()


_STATUS_LABELS = {
    "GOOD_FOR_LOADING": "Good for loading",
    "GOOD_AS_SPARE": "Good as spare",
    "BAD": "Bad",
    "UNKNOWN": "Unknown",
}


def _status_counts(
    loading_status: dict[str, dict[str, object]],
) -> dict[str, int]:
    return {
        label: sum(
            result["STATUS"] == status
            for result in loading_status.values()
        )
        for status, label in _STATUS_LABELS.items()
    }


def render_overview_page(df: pd.DataFrame) -> None:
    st.subheader("Overview")

    if df.empty:
        st.info("No confirmed TXT imports. Use Import TXT to preview and confirm measurements.")
        return

    loading_status = classify_module_loading_status(df)
    counts = _status_counts(loading_status)

    columns = st.columns(5)
    columns[0].metric("Total modules", len(df))
    for column, label in zip(columns[1:], _STATUS_LABELS.values()):
        column.metric(label, counts[label])

    left, right = st.columns(2)
    with left:
        st.pyplot(plot_loading_status_pie(loading_status), clear_figure=True)
    with right:
        st.pyplot(plot_batch_status_stacked(loading_status), clear_figure=True)

    left, right = st.columns(2)
    with left:
        st.pyplot(plot_module_width_histogram(df), clear_figure=True)
    with right:
        st.pyplot(plot_module_length_histogram(df), clear_figure=True)

    st.subheader("Batch summary")
    batches = sorted(
        {
            result["BATCH"]
            for result in loading_status.values()
            if result["BATCH"] is not None
        },
        key=str,
    )
    rows = []
    for batch in batches:
        batch_results = {
            sn: result
            for sn, result in loading_status.items()
            if result["BATCH"] == batch
        }
        rows.append(
            {
                "BATCH": batch,
                "Total": len(batch_results),
                **_status_counts(batch_results),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


_STATUS_STYLE = {
    "GOOD_FOR_LOADING": ("GOOD", "good", "#15803d", "#dcfce7"),
    "GOOD_AS_SPARE": ("SPARE", "spare", "#a16207", "#fef08a"),
    "BAD": ("BAD", "bad", "#dc2626", "#fee2e2"),
    "UNKNOWN": ("UNKNOWN", "unknown", "#6b7280", "#e5e7eb"),
}


def toggle_status_filter(status: str) -> None:
    cancel_module_edit()
    current = st.session_state.get("module_status_filter")
    st.session_state["module_status_filter"] = None if current == status else status


def render_module_information_page(shown: pd.DataFrame) -> None:
    st.header("Module Info")
    st.subheader("Module List Summary")
    if shown.empty:
        cancel_module_edit()
        st.info("No modules match the current selection.")
        return
    loading_status = classify_module_loading_status(shown)
    active_status = st.session_state.get("module_status_filter")
    for column, (status, (label, style, _, _)) in zip(st.columns(4), _STATUS_STYLE.items()):
        count = sum(result["STATUS"] == status for result in loading_status.values())
        with column.container(key=f"status_{style}"):
            st.button(f"{label} · {count}", key=f"filter_{status}", width="stretch",
                      type="primary" if active_status == status else "secondary",
                      on_click=toggle_status_filter, args=(status,))

    if active_status:
        ids = [sn for sn, result in loading_status.items() if result["STATUS"] == active_status]
        shown = shown.loc[shown["SERIAL_NUMBER"].isin(ids)]
        st.caption(f"{len(shown)} modules · {_STATUS_STYLE[active_status][0]} · click the active status again to show all")
    else:
        st.caption(f"{len(shown)} modules · click any row to expand or collapse its details")
    edit = st.session_state.get("module_edit")
    if edit and (edit["sn"] not in set(shown["SERIAL_NUMBER"])
                 or not st.session_state.get(f"module_detail_{edit['sn']}", False)):
        cancel_module_edit()
    overview = shown[["SERIAL_NUMBER", "BATCH", "MODULE_WIDTH", "MODULE_LENGTH"]].copy()
    overview["STATUS"] = overview["SERIAL_NUMBER"].map(
        {sn: _STATUS_STYLE[result["STATUS"]][0] for sn, result in loading_status.items()}
    )
    if shown.empty:
        st.info("No modules in this status. Choose another status or click it again to clear the filter.")
        return
    with st.container(key="module_list", border=True):
        st.markdown(
            '<div class="module-list-header"><span>SERIAL_NUMBER</span><span>BATCH</span>'
            '<span>WIDTH (mm)</span><span>LENGTH (mm)</span><span>STATUS</span></div>',
            unsafe_allow_html=True,
        )
        for _, row in overview.iterrows():
            sn = str(row["SERIAL_NUMBER"])
            result = loading_status[sn]
            style = _STATUS_STYLE[result["STATUS"]][1]
            with st.container(key=f"module_row_{style}_{sn}"):
                detail_key = f"module_detail_{sn}"
                # Preserve open state when saved metadata changes the row label.
                panel = st.expander(module_row_label(row.to_dict()),
                                    expanded=bool(st.session_state.get(detail_key, False)),
                                    key=detail_key, on_change="rerun")
                if panel.open:
                    with panel:
                        if not READ_ONLY and render_inline_module_editor(base_df, import_store, IMPORT_STORE_PATH, sn):
                            continue
                        single = shown.loc[shown["SERIAL_NUMBER"] == sn]
                        metrics = calculate_asic_mf_edge_metrics(single)
                        details = single.merge(build_asic_metrics_table(metrics),
                                               on=["SERIAL_NUMBER", "BATCH"], how="left")
                        values = details.iloc[0].to_dict()
                        detail_checks = build_module_detail_checks(
                            values, result["CHECKS"], loading_specifications["loading"])
                        st.dataframe(styled_module_detail_table(values, detail_checks),
                                     width="stretch", row_height=36, hide_index=True,
                                     column_config={"PASS": st.column_config.TextColumn(
                                         "PASS", help="⚠ MISSING: enabled check lacks data. SKIPPED: disabled check. "
                                         "Raw edge/gap rows are diagnostic checks; overall status uses the existing aggregate rules. "
                                         "A missing check does not necessarily make the overall module UNKNOWN.")})
                elif st.session_state.get("module_edit", {}).get("sn") == sn:
                    cancel_module_edit()

    st.divider()
    st.subheader("Statistics")
    st.caption("Statistics and plots use the same modules shown in the list above.")
    statistics = calculate_dimension_statistics(shown)
    st.dataframe(pd.DataFrame({
        name: values for name, values in statistics.items() if isinstance(values, dict)
    }).transpose(), width="stretch", row_height=40)

    st.subheader("Plots")
    plot_type = st.radio("Plot", ["Module Dimensions", "Histograms", "ASIC MF Edge"],
                         horizontal=True, label_visibility="collapsed", key="plot_type")
    if plot_type == "Module Dimensions":
        figure = plot_module_dimensions(shown)
    elif plot_type == "Histograms":
        bins = st.slider("Histogram bins", min_value=5, max_value=50, value=20)
        figure = plot_dimension_histograms(shown, bins=bins)
    else:
        figure = plot_asic_mf_edge_metrics(shown)
    st.pyplot(figure, clear_figure=True)


try:
    if READ_ONLY and not IMPORT_STORE_PATH.is_file():
        raise ValueError("Demo snapshot is missing. Rebuild the sharing bundle.")
    base_df = empty_module_data()
    import_store = load_store(IMPORT_STORE_PATH)
    df = confirmed_module_data(import_store)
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


def navigate(page):
    cancel_module_edit()
    st.session_state["navigation_page"] = page


with st.sidebar:
    st.header("HGTD DB")
    st.caption("MODULE METROLOGY")
    st.caption(f"{len(df)} modules · confirmed TXT imports")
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
        render_module_information_page(shown)
except (ValueError, OSError) as error:
    st.error(str(error))
