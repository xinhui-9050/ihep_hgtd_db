from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd
from matplotlib.figure import Figure
from pydantic import BaseModel

from .analysis import (
    calculate_asic_mf_edge_metrics,
    calculate_dimension_statistics,
)
from .plots import (
    plot_asic_mf_edge_metrics,
    plot_dimension_histograms,
    plot_module_dimensions,
)
from .query import get_module_data, search_modules
from .schemas import (
    CreatePlotArguments,
    GetModuleDataArguments,
    GetStatisticsArguments,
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
