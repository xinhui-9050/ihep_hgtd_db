from __future__ import annotations

import pandas as pd

from .registry import ToolResult, execute_tool


MODULE_DATA_REQUEST = "查看所选模块数据"
DIMENSION_STATISTICS_REQUEST = "查看所选模块长宽统计"

FIXED_REQUESTS = (
    MODULE_DATA_REQUEST,
    DIMENSION_STATISTICS_REQUEST,
)


def run_fixed_request(
    df: pd.DataFrame,
    request: str,
    module_ids: list[str],
) -> ToolResult:
    if request == MODULE_DATA_REQUEST:
        tool_name = "get_module_data"
        arguments = {
            "module_ids": module_ids,
        }
    elif request == DIMENSION_STATISTICS_REQUEST:
        tool_name = "get_statistics"
        arguments = {
            "module_ids": module_ids,
            "statistics_type": "dimension_summary",
        }
    else:
        raise ValueError(f"不支持的固定需求: {request}")

    return execute_tool(
        df,
        tool_name,
        arguments,
    )
