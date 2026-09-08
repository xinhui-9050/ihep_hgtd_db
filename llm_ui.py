"""Preserved natural-language panel; not mounted in the DB-only frontend."""
from pathlib import Path
from time import perf_counter

import pandas as pd
import streamlit as st

from llm_adapter.ollama_client import load_ollama_config
from llm_adapter.tool_router import LLMRequestError, run_natural_language_request
from tooling.presentation import format_tool_result
from tooling.trace import TraceWriteError, build_request_trace, write_request_trace


def render_natural_language_panel(
    df: pd.DataFrame,
    selected_serial_numbers: list[str],
    serial_number_options: list[str],
    loading_specifications: dict,
    *,
    trace_data_file: str,
    trace_output_directory: Path,
    root: Path,
) -> None:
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
            data_file=trace_data_file,
            spec_version=spec_version,
            result=result,
        )
        path = write_request_trace(trace, trace_output_directory)
        return path.relative_to(root).as_posix()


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

