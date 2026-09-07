from __future__ import annotations

from pathlib import Path
from time import perf_counter

import pandas as pd
import streamlit as st

from llm_adapter.ollama_client import load_ollama_config
from llm_adapter.tool_router import (
    LLMRequestError,
    run_natural_language_request,
)
from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.data_loader import load_data
from metrology.loading import classify_module_loading_status
from metrology.module_query import (
    search_modules,
    sort_modules_by_serial_number,
)
from metrology.plotting import (
    plot_asic_mf_edge_metrics,
    plot_dimension_histograms,
    plot_module_dimensions,
)
from metrology.specifications import (
    load_loading_specs,
    load_spec_column_bindings,
)
from metrology.statistics import calculate_dimension_statistics
from tooling.presentation import format_pass_indicator, format_tool_result
from tooling.trace import (
    TraceWriteError,
    build_request_trace,
    write_request_trace,
)


ROOT = Path(__file__).parent
DATA_PATH = ROOT / "data" / "data.csv"
TRACE_OUTPUT_DIRECTORY = ROOT / "logs" / "traces"
TRACE_DATA_FILE = DATA_PATH.relative_to(ROOT).as_posix()


st.set_page_config(
    page_title="HGTD Metrology",
    page_icon="📐",
    layout="wide",
)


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
    return pd.DataFrame(display_checks).transpose()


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


def persist_request_trace(
    *,
    query: str,
    tool: str | None,
    arguments: dict[str, object] | None,
    spec_version: str,
    result: dict[str, object],
) -> str:
    trace = build_request_trace(
        query=query,
        tool=tool,
        arguments=arguments,
        data_file=TRACE_DATA_FILE,
        spec_version=spec_version,
        result=result,
    )
    path = write_request_trace(trace, TRACE_OUTPUT_DIRECTORY)
    return path.relative_to(ROOT).as_posix()


try:
    df = load_cached_data(
        str(DATA_PATH),
        DATA_PATH.stat().st_mtime,
    )
    loading_specifications = load_loading_specs()
    load_spec_column_bindings(
        spec_names=loading_specifications["loading"],
        csv_columns=df.columns,
    )
except (FileNotFoundError, ValueError) as error:
    st.error(str(error))
    st.stop()


st.title("HGTD Metrology Dashboard")
st.caption(
    "Select modules to inspect measurements, statistics, "
    "loading status, and distributions."
)

sorted_modules = sort_modules_by_serial_number(df)
serial_number_options = (
    sorted_modules["SERIAL_NUMBER"]
    .astype(str)
    .drop_duplicates()
    .tolist()
)

if "pending_serial_number_selection" in st.session_state:
    st.session_state["selected_serial_numbers"] = st.session_state.pop(
        "pending_serial_number_selection"
    )

selected_serial_numbers = st.multiselect(
    "Select module serial numbers",
    options=serial_number_options,
    placeholder="Choose one or more modules",
    key="selected_serial_numbers",
)

request_tab, measurements_tab, status_tab, plots_tab = st.tabs(
    [
        "Natural Language Request",
        "Measurements & Statistics",
        "Loading Status",
        "Plots",
    ]
)


with request_tab:
    st.subheader("Ask about modules")
    st.caption(
        "Examples: 选择20-23号模块；选择所有模块；选择长度大于"
        "22.3 mm的模块；查看所选模块数据；画出所选模块的长宽分布。"
    )

    selection_notice = st.session_state.pop(
        "natural_language_selection_notice",
        None,
    )

    if selection_notice:
        st.success(selection_notice)

    with st.form("natural_language_request"):
        request_text = st.text_input(
            "Request",
            placeholder="Describe one selection, data, statistics, or plot request",
        )
        request_submitted = st.form_submit_button("Run request")

    if request_submitted:
        started_at = perf_counter()
        model_name = "unknown"

        try:
            ollama_config = load_ollama_config()
            model_name = ollama_config.model

            with st.spinner("Selecting and running a tool..."):
                execution = run_natural_language_request(
                    df,
                    request_text,
                    selected_serial_numbers,
                    available_module_ids=serial_number_options,
                    config=ollama_config,
                )

            result_text = format_tool_result(execution.tool_result)
            actual_module_ids = execution.tool_call.arguments.get(
                "module_ids",
                [],
            )

            if execution.tool_call.name == "select_modules":
                actual_module_ids = execution.tool_result.data["module_ids"]

            trace_file = None

            try:
                trace_file = persist_request_trace(
                    query=request_text,
                    tool=execution.tool_call.name,
                    arguments=execution.tool_call.arguments,
                    spec_version=loading_specifications["spec_version"],
                    result=execution.tool_result.to_llm_payload(),
                )
            except TraceWriteError as trace_error:
                st.error(str(trace_error))

            st.session_state["last_evaluation_trace"] = {
                "request": request_text.strip(),
                "model": model_name,
                "status": "SUCCESS",
                "actual_tool": execution.tool_call.name,
                "actual_arguments": execution.tool_call.arguments,
                "actual_module_ids": actual_module_ids,
                "actual_result_or_error": result_text,
                "trace_file": trace_file,
                "latency_seconds": round(
                    perf_counter() - started_at,
                    3,
                ),
            }

            if execution.tool_call.name == "select_modules":
                selected_ids = execution.tool_result.data["module_ids"]
                st.session_state["pending_serial_number_selection"] = (
                    selected_ids
                )
                st.session_state["natural_language_selection_notice"] = (
                    result_text
                )
                st.rerun()

            st.markdown(result_text)

            if execution.tool_result.figure is not None:
                st.pyplot(
                    execution.tool_result.figure,
                    clear_figure=True,
                )

        except (LLMRequestError, ValueError) as error:
            trace_file = None

            try:
                trace_file = persist_request_trace(
                    query=request_text,
                    tool=None,
                    arguments=None,
                    spec_version=loading_specifications["spec_version"],
                    result={"error": str(error)},
                )
            except TraceWriteError as trace_error:
                st.error(str(trace_error))

            st.session_state["last_evaluation_trace"] = {
                "request": request_text.strip(),
                "model": model_name,
                "status": "ERROR",
                "actual_tool": None,
                "actual_arguments": None,
                "actual_module_ids": list(selected_serial_numbers),
                "actual_result_or_error": str(error),
                "trace_file": trace_file,
                "latency_seconds": round(
                    perf_counter() - started_at,
                    3,
                ),
            }
            st.error(str(error))

    last_evaluation_trace = st.session_state.get("last_evaluation_trace")

    if last_evaluation_trace:
        with st.expander("Last Evaluation Trace", expanded=True):
            st.json(last_evaluation_trace, expanded=True)


if not selected_serial_numbers:
    with measurements_tab:
        st.info("Select modules manually or with a natural-language request.")
    with status_tab:
        st.info("Select modules manually or with a natural-language request.")
    with plots_tab:
        st.info("Select modules manually or with a natural-language request.")
    st.stop()


try:
    modules = search_modules(
        df,
        module_ids=selected_serial_numbers,
    )
    asic_metrics = calculate_asic_mf_edge_metrics(modules)
    measurements = modules.merge(
        build_asic_metrics_table(asic_metrics),
        on=["SERIAL_NUMBER", "BATCH"],
        how="left",
        sort=False,
    )
    statistics = calculate_dimension_statistics(modules)
    loading_status = classify_module_loading_status(modules)
except ValueError as error:
    st.error(str(error))
    st.stop()


with measurements_tab:
    st.subheader("Measurements")
    st.dataframe(
        measurements,
        hide_index=True,
        use_container_width=True,
    )

    st.subheader("Statistics")
    st.metric("Selected modules", statistics["MODULE_COUNT"])

    statistic_groups = {
        name: values
        for name, values in statistics.items()
        if isinstance(values, dict)
    }
    statistics_table = pd.DataFrame(statistic_groups).transpose()

    st.dataframe(
        statistics_table,
        use_container_width=True,
    )


with status_tab:
    good_count = sum(
        result["STATUS"] == "GOOD_FOR_LOADING"
        for result in loading_status.values()
    )
    spare_count = sum(
        result["STATUS"] == "GOOD_AS_SPARE"
        for result in loading_status.values()
    )
    bad_count = sum(
        result["STATUS"] == "BAD"
        for result in loading_status.values()
    )
    unknown_count = sum(
        result["STATUS"] == "UNKNOWN"
        for result in loading_status.values()
    )

    good_column, spare_column, bad_column, unknown_column = st.columns(4)
    good_column.metric("Good for loading", good_count)
    spare_column.metric("Good as spare", spare_count)
    bad_column.metric("Bad", bad_count)
    unknown_column.metric("Unknown", unknown_count)

    status_groups = {
        "GOOD_FOR_LOADING": [
            serial_number
            for serial_number, result in loading_status.items()
            if result["STATUS"] == "GOOD_FOR_LOADING"
        ],
        "GOOD_AS_SPARE": [
            serial_number
            for serial_number, result in loading_status.items()
            if result["STATUS"] == "GOOD_AS_SPARE"
        ],
        "BAD": [
            serial_number
            for serial_number, result in loading_status.items()
            if result["STATUS"] == "BAD"
        ],
        "UNKNOWN": [
            serial_number
            for serial_number, result in loading_status.items()
            if result["STATUS"] == "UNKNOWN"
        ],
    }

    (
        good_list_column,
        spare_list_column,
        bad_list_column,
        unknown_list_column,
    ) = st.columns(4)
    status_columns = [
        (
            good_list_column,
            "Good for loading",
            status_groups["GOOD_FOR_LOADING"],
        ),
        (
            spare_list_column,
            "Good as spare",
            status_groups["GOOD_AS_SPARE"],
        ),
        (
            bad_list_column,
            "Bad",
            status_groups["BAD"],
        ),
        (
            unknown_list_column,
            "Unknown",
            status_groups["UNKNOWN"],
        ),
    ]

    for column, title, serial_numbers in status_columns:
        with column:
            st.markdown(f"#### {title}")

            if not serial_numbers:
                st.caption("No modules")

            for serial_number in serial_numbers:
                if st.button(
                    serial_number,
                    key=f"status_{serial_number}",
                    use_container_width=True,
                ):
                    st.session_state["selected_status_sn"] = serial_number

    selected_status_sn = st.session_state.get("selected_status_sn")

    if selected_status_sn not in loading_status:
        selected_status_sn = None
        st.session_state.pop("selected_status_sn", None)

    if selected_status_sn is None:
        st.info("Select a serial number to inspect its checks.")
    else:
        selected_status = loading_status[selected_status_sn]
        st.subheader(f"{selected_status_sn} checks")
        st.caption(selected_status["STATUS"])
        st.markdown("#### Section classification")
        st.dataframe(
            build_loading_sections_table(selected_status["SECTIONS"]),
            use_container_width=True,
        )
        st.markdown("#### Individual checks")
        st.dataframe(
            build_loading_checks_table(selected_status["CHECKS"]),
            use_container_width=True,
        )


with plots_tab:
    dimensions_tab, histograms_tab, asic_tab = st.tabs(
        [
            "Module Dimensions",
            "Histograms",
            "ASIC MF Edge",
        ]
    )

    with dimensions_tab:
        dimension_figure = plot_module_dimensions(modules)
        st.pyplot(
            dimension_figure,
            clear_figure=True,
        )

    with histograms_tab:
        bins = st.slider(
            "Histogram bins",
            min_value=5,
            max_value=50,
            value=20,
        )
        histogram_figure = plot_dimension_histograms(
            modules,
            bins=bins,
        )
        st.pyplot(
            histogram_figure,
            clear_figure=True,
        )

    with asic_tab:
        asic_figure = plot_asic_mf_edge_metrics(modules)
        st.pyplot(
            asic_figure,
            clear_figure=True,
        )
