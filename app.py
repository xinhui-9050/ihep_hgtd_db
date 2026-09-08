from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from db_ui import render_db_actions
from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.data_loader import load_data
from metrology.import_store import load_store, merged_data
from metrology.loading import classify_module_loading_status
from metrology.module_query import search_modules, sort_modules_by_serial_number
from metrology.plotting import (
    plot_asic_mf_edge_metrics,
    plot_dimension_histograms,
    plot_module_dimensions,
)
from metrology.specifications import load_loading_specs, load_spec_column_bindings
from metrology.statistics import calculate_dimension_statistics
from tooling.presentation import format_pass_indicator


ROOT = Path(__file__).parent
DATA_PATH = ROOT / "data" / "data.csv"
IMPORT_STORE_PATH = ROOT / "data" / "imported" / "modules.json"

st.set_page_config(page_title="HGTD Metrology", page_icon="📐", layout="wide")


@st.cache_data(show_spinner=False)
def load_cached_data(
    csv_path: str,
    modified_time: float,
) -> pd.DataFrame:
    return load_data(csv_path)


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


def render_data_page(df, base_df, import_store, selected):
    shown = search_modules(df, module_ids=selected) if selected else df
    shown = sort_modules_by_serial_number(shown)
    loading_status = classify_module_loading_status(shown) if not shown.empty else {}
    overview = shown[["SERIAL_NUMBER", "BATCH", "MODULE_WIDTH", "MODULE_LENGTH"]].copy()
    overview["LOADING_STATUS"] = overview["SERIAL_NUMBER"].map(
        {sn: result["STATUS"] for sn, result in loading_status.items()}
    )

    st.caption(f"{len(shown)} modules · " + ("Selected modules" if selected else "All modules"))
    for column, label, status in zip(
        st.columns(4),
        ["Good for loading", "Good as spare", "Bad", "Unknown"],
        ["GOOD_FOR_LOADING", "GOOD_AS_SPARE", "BAD", "UNKNOWN"],
    ):
        column.metric(label, sum(result["STATUS"] == status for result in loading_status.values()))

    render_db_actions(base_df, df, import_store, IMPORT_STORE_PATH, ROOT / "input", selected)
    st.dataframe(overview, hide_index=True, use_container_width=True)
    with st.expander("All measurement columns"):
        st.dataframe(shown, hide_index=True, use_container_width=True)


def render_analysis_page(df, selected):
    if not selected:
        st.info("Select modules above to inspect statistics, loading checks, or plots.")
        return
    modules = search_modules(df, module_ids=selected)
    statistics_tab, checks_tab, plots_tab = st.tabs(["Statistics", "Loading checks", "Plots"])
    with statistics_tab:
        statistics = calculate_dimension_statistics(modules)
        st.metric("Selected modules", statistics["MODULE_COUNT"])
        st.dataframe(pd.DataFrame({
            name: values for name, values in statistics.items() if isinstance(values, dict)
        }).transpose(), use_container_width=True)
        with st.expander("Measurements and derived ASIC metrics"):
            asic_metrics = calculate_asic_mf_edge_metrics(modules)
            measurements = modules.merge(
                build_asic_metrics_table(asic_metrics),
                on=["SERIAL_NUMBER", "BATCH"], how="left", sort=False,
            )
            st.dataframe(measurements, hide_index=True, use_container_width=True)
    with checks_tab:
        loading_status = classify_module_loading_status(modules)
        sn = st.selectbox("Module checks", selected)
        result = loading_status[sn]
        st.caption(result["STATUS"])
        st.dataframe(build_loading_sections_table(result["SECTIONS"]), use_container_width=True)
        with st.expander("Individual checks"):
            st.dataframe(build_loading_checks_table(result["CHECKS"]), use_container_width=True)
    with plots_tab:
        plot_type = st.selectbox("Plot", ["Module Dimensions", "Histograms", "ASIC MF Edge"])
        if plot_type == "Module Dimensions":
            figure = plot_module_dimensions(modules)
        elif plot_type == "Histograms":
            bins = st.slider("Histogram bins", min_value=5, max_value=50, value=20)
            figure = plot_dimension_histograms(modules, bins=bins)
        else:
            figure = plot_asic_mf_edge_metrics(modules)
        st.pyplot(figure, clear_figure=True)


try:
    base_df = load_cached_data(str(DATA_PATH), DATA_PATH.stat().st_mtime)
    import_store = load_store(IMPORT_STORE_PATH)
    df = merged_data(base_df, import_store)
    loading_specifications = load_loading_specs()
    load_spec_column_bindings(spec_names=loading_specifications["loading"], csv_columns=df.columns)
except (OSError, ValueError) as error:
    st.error(str(error))
    st.stop()

st.title("HGTD Metrology")
page = st.radio("View", ["Data", "Analysis"], horizontal=True, label_visibility="collapsed")
sorted_modules = sort_modules_by_serial_number(df)
serial_number_options = sorted_modules["SERIAL_NUMBER"].astype(str).drop_duplicates().tolist()
selected_serial_numbers = st.multiselect(
    "Select module serial numbers",
    options=serial_number_options,
    placeholder="Search SNs · leave empty to view all modules",
    key="selected_serial_numbers",
)

try:
    if page == "Data":
        render_data_page(df, base_df, import_store, selected_serial_numbers)
    else:
        render_analysis_page(df, selected_serial_numbers)
except (ValueError, OSError) as error:
    st.error(str(error))
