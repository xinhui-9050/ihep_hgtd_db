from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd
from matplotlib.figure import Figure
from pydantic import BaseModel

from metrology.asic_metrics import calculate_asic_mf_edge_metrics
from metrology.loading import classify_module_loading_status
from metrology.module_query import (
    get_module_data,
    search_modules,
    select_module_serial_numbers,
)
from metrology.plotting import (
    plot_asic_mf_edge_metrics,
    plot_dimension_histograms,
    plot_module_dimensions,
)
from metrology.statistics import calculate_dimension_statistics
from .schemas import (
    CreatePlotArguments,
    GetModuleDataArguments,
    GetStatisticsArguments,
    SelectModulesArguments,
)


@dataclass
class ToolResult:
    tool_name: str
    data: dict[str, Any]
    figure: Figure | None = None

    def to_llm_payload(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "data": self.data,
        }


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    arguments_model: type[BaseModel]
    handler: Callable[[pd.DataFrame, BaseModel], ToolResult]


ASIC_DERIVED_SELECTION_FIELDS = {
    "ASIC_MF_EDGE_HV_MEAN",
    "ASIC_MF_EDGE_HV_DIFFERENCE",
    "ASIC_MF_EDGE_LV_MEAN",
    "ASIC_MF_EDGE_LV_DIFFERENCE",
}


def _select_modules(
    df: pd.DataFrame,
    module_ids: list[str],
) -> pd.DataFrame:
    modules = search_modules(df, module_ids=module_ids)
    found_module_ids = set(modules["SERIAL_NUMBER"].astype(str))
    missing_module_ids = [
        module_id
        for module_id in module_ids
        if module_id not in found_module_ids
    ]

    if missing_module_ids:
        raise ValueError(
            f"Modules not found: {', '.join(missing_module_ids)}"
        )

    return modules


def _add_derived_selection_fields(
    df: pd.DataFrame,
    requested_fields: set[str],
) -> pd.DataFrame:
    selection_df = df.copy()

    if requested_fields & ASIC_DERIVED_SELECTION_FIELDS:
        metrics = calculate_asic_mf_edge_metrics(df)
        selection_df["ASIC_MF_EDGE_HV_MEAN"] = selection_df[
            "SERIAL_NUMBER"
        ].map(
            lambda module_id: metrics[str(module_id)]["HV"]["MEAN"]
        )
        selection_df["ASIC_MF_EDGE_HV_DIFFERENCE"] = selection_df[
            "SERIAL_NUMBER"
        ].map(
            lambda module_id: metrics[str(module_id)]["HV"]["DIFFERENCE"]
        )
        selection_df["ASIC_MF_EDGE_LV_MEAN"] = selection_df[
            "SERIAL_NUMBER"
        ].map(
            lambda module_id: metrics[str(module_id)]["LV"]["MEAN"]
        )
        selection_df["ASIC_MF_EDGE_LV_DIFFERENCE"] = selection_df[
            "SERIAL_NUMBER"
        ].map(
            lambda module_id: metrics[str(module_id)]["LV"]["DIFFERENCE"]
        )

    if "LOADING_STATUS" in requested_fields:
        loading_status = classify_module_loading_status(df)
        selection_df["LOADING_STATUS"] = selection_df[
            "SERIAL_NUMBER"
        ].map(
            lambda module_id: loading_status[str(module_id)]["STATUS"]
        )

    return selection_df


def _select_module_ids(
    df: pd.DataFrame,
    arguments: BaseModel,
) -> ToolResult:
    parsed = SelectModulesArguments.model_validate(arguments)
    requested_fields = {
        condition.field
        for condition in parsed.conditions
    }
    selection_df = _add_derived_selection_fields(df, requested_fields)
    parsed_arguments = parsed.model_dump()
    module_ids = select_module_serial_numbers(
        selection_df,
        **parsed_arguments,
    )

    return ToolResult(
        tool_name="select_modules",
        data={
            "selection_type": parsed.selection_type,
            "module_count": len(module_ids),
            "module_ids": module_ids,
            "criteria": parsed_arguments,
        },
    )


def _get_module_data(
    df: pd.DataFrame,
    arguments: BaseModel,
) -> ToolResult:
    parsed = GetModuleDataArguments.model_validate(arguments)
    modules = _select_modules(df, parsed.module_ids)
    module_data = {
        module_id: get_module_data(modules, module_id)
        for module_id in parsed.module_ids
    }

    return ToolResult(
        tool_name="get_module_data",
        data={
            "module_count": len(module_data),
            "modules": module_data,
        },
    )


def _get_statistics(
    df: pd.DataFrame,
    arguments: BaseModel,
) -> ToolResult:
    parsed = GetStatisticsArguments.model_validate(arguments)
    modules = _select_modules(df, parsed.module_ids)

    if parsed.statistics_type == "dimension_summary":
        statistics = calculate_dimension_statistics(modules)
    else:
        statistics = calculate_asic_mf_edge_metrics(modules)

    return ToolResult(
        tool_name="get_statistics",
        data={
            "module_ids": parsed.module_ids,
            "statistics_type": parsed.statistics_type,
            "statistics": statistics,
        },
    )


def _create_plot(
    df: pd.DataFrame,
    arguments: BaseModel,
) -> ToolResult:
    parsed = CreatePlotArguments.model_validate(arguments)
    modules = _select_modules(df, parsed.module_ids)

    if parsed.plot_type == "module_dimensions":
        figure = plot_module_dimensions(modules)
    elif parsed.plot_type == "dimension_histograms":
        figure = plot_dimension_histograms(modules, bins=parsed.bins)
    else:
        figure = plot_asic_mf_edge_metrics(modules)

    return ToolResult(
        tool_name="create_plot",
        data={
            "plot_type": parsed.plot_type,
            "module_count": len(modules),
            "module_ids": parsed.module_ids,
        },
        figure=figure,
    )


TOOL_REGISTRY = {
    "select_modules": ToolSpec(
        name="select_modules",
        description=(
            "Replace the frontend module selection. Select one or more exact "
            "serial numbers, an inclusive range of trailing SN numbers, all "
            "modules, or modules matching deterministic field conditions. "
            "Use this tool only when the user asks to select or filter which "
            "modules are active."
        ),
        arguments_model=SelectModulesArguments,
        handler=_select_module_ids,
    ),
    "get_module_data": ToolSpec(
        name="get_module_data",
        description=(
            "Return measurement data for one or more modules in the requested "
            "SN order."
        ),
        arguments_model=GetModuleDataArguments,
        handler=_get_module_data,
    ),
    "get_statistics": ToolSpec(
        name="get_statistics",
        description=(
            "Return a dimension summary or calculated ASIC MF Edge metrics "
            "for selected modules."
        ),
        arguments_model=GetStatisticsArguments,
        handler=_get_statistics,
    ),
    "create_plot": ToolSpec(
        name="create_plot",
        description=(
            "Create a module dimension plot, dimension histogram, or ASIC MF "
            "Edge plot for selected modules. Use dimension_histograms only "
            "when the user explicitly asks for a histogram or 直方图; use "
            "module_dimensions for per-module length-width values or 长宽分布."
        ),
        arguments_model=CreatePlotArguments,
        handler=_create_plot,
    ),
}


def get_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "input_schema": spec.arguments_model.model_json_schema(),
        }
        for spec in TOOL_REGISTRY.values()
    ]


def execute_tool(
    df: pd.DataFrame,
    tool_name: str,
    arguments: dict[str, Any],
) -> ToolResult:
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {tool_name}")

    spec = TOOL_REGISTRY[tool_name]
    parsed_arguments = spec.arguments_model.model_validate(arguments)
    return spec.handler(df, parsed_arguments)
