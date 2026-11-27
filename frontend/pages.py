"""Overview and module pages with explicit data, specifications and store dependencies."""
from pathlib import Path

import pandas as pd
import streamlit as st

from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.histograms import HISTOGRAM_GROUPS, plot_metrology_histograms
from metrology.loading import build_module_detail_checks, classify_module_loading_status
from metrology.plotting import (
    plot_asic_mf_edge_metrics, plot_assembly_progress,
    plot_loading_status_pie, plot_module_dimensions, plot_module_length_histogram,
    plot_module_width_histogram,
)
from metrology.statistics import calculate_dimension_statistics, summarize_assembly_progress
from frontend.editor import render_batch_module_editor, render_inline_module_editor
from frontend.state import cancel_module_edit, toggle_status_filter
from ui_tables import build_asic_metrics_table, module_row_label, styled_module_detail_table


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
        st.info("No modules in data/data.csv. Use Import TXT to add measurements.")
        return

    loading_status = classify_module_loading_status(df)
    counts = _status_counts(loading_status)
    progress = summarize_assembly_progress(df, loading_status)

    columns = st.columns(5)
    columns[0].metric("Total modules", len(df))
    for column, label in zip(columns[1:], _STATUS_LABELS.values()):
        column.metric(label, counts[label])

    st.subheader("Assembly progress")
    st.pyplot(plot_assembly_progress(progress), clear_figure=True, width="stretch")
    st.caption(f"{progress['DATED_COUNT']} modules have a recorded assembly date. "
               f"Date not recorded: {progress['UNDATED_COUNT']} modules; excluded from the dated cumulative count.")
    table = pd.DataFrame(progress["ROWS"]).rename(columns={
        "ASSEMBLY_DATE": "Assembly date", "MODULE_COUNT": "Assembled",
        "CUMULATIVE_COUNT": "Cumulative", **_STATUS_LABELS,
    })
    table["Assembly date"] = table["Assembly date"].fillna("Date not recorded")
    table["Cumulative"] = table["Cumulative"].astype("Int64")
    st.dataframe(table.astype(object).where(pd.notna(table), ""),
                 hide_index=True, width="stretch")

    status_column, width_column, length_column = st.columns(3)
    with status_column:
        st.pyplot(plot_loading_status_pie(loading_status), clear_figure=True)
    with width_column:
        st.pyplot(plot_module_width_histogram(df), clear_figure=True)
    with length_column:
        st.pyplot(plot_module_length_histogram(df), clear_figure=True)


_STATUS_STYLE = {
    "GOOD_FOR_LOADING": ("GOOD", "good", "#15803d", "#dcfce7"),
    "GOOD_AS_SPARE": ("SPARE", "spare", "#a16207", "#fef08a"),
    "BAD": ("BAD", "bad", "#dc2626", "#fee2e2"),
    "UNKNOWN": ("UNKNOWN", "unknown", "#6b7280", "#e5e7eb"),
}


def render_module_information_page(shown: pd.DataFrame, *, base_df: pd.DataFrame,
                                   import_store: dict, store_path: Path,
                                   loading_specifications: dict, read_only: bool = False) -> None:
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
    edit = st.session_state.get("module_edit") or st.session_state.get("module_delete")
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
    if not read_only:
        explicit_selection = set(st.session_state.get("selected_serial_numbers", []))
        render_batch_module_editor(import_store, store_path,
                                   [sn for sn in shown["SERIAL_NUMBER"] if sn in explicit_selection])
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
                        if not read_only and render_inline_module_editor(base_df, import_store, store_path, sn):
                            continue
                        _render_module_details(shown.loc[shown["SERIAL_NUMBER"] == sn],
                                               result, loading_specifications)
                        relationships = import_store["modules"][sn].get("parttree", [])
                        if relationships:
                            tree_panel = st.expander("Component relationships", expanded=False,
                                                     key=f"parttree_detail_{sn}", on_change="rerun")
                            if tree_panel.open:
                                with tree_panel:
                                    st.dataframe(pd.DataFrame(relationships).fillna(""),
                                                 hide_index=True, width="stretch")
                elif (st.session_state.get("module_edit", {}).get("sn") == sn
                      or st.session_state.get("module_delete", {}).get("sn") == sn):
                    cancel_module_edit()

    _render_statistics_and_plots(shown)

def _render_module_details(single, result, loading_specifications):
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

def _render_statistics_and_plots(shown):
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
        group = st.radio("Measurement group", list(HISTOGRAM_GROUPS), horizontal=True,
                         key="histogram_group")
        bins = st.slider("Histogram bins", min_value=5, max_value=50, value=20)
        if group == "Glue amount":
            st.caption("Glue amount uses saved GLUE_WEIGHT (mg); unfilled values are not estimated from module weight.")
        elif group == "Loading glue heights":
            st.caption("Saved module thickness at HV_C, HV_WB, LV_C and LV_WB (mm), shown separately.")
        elif group in {"Alignment", "Module gaps"}:
            st.caption("Raw edge and sensor-gap limits are reference checks; overall status retains the existing aggregate rules.")
        figure = plot_metrology_histograms(shown, group=group, bins=bins)
    else:
        figure = plot_asic_mf_edge_metrics(shown)
    st.pyplot(figure, clear_figure=True)
