from typing import Any

from .tools import ToolResult


def _format_number(
    value: int | float | None,
    unit: str = "",
) -> str:
    if value is None:
        return "缺失"

    return f"{float(value):.4f}{unit}"


def _format_module_data(data: dict[str, Any]) -> str:
    lines = [f"共查询到 **{data['module_count']}** 个模块。"]

    for serial_number, module in data["modules"].items():
        lines.extend(
            [
                "",
                f"**{serial_number}**（Batch {module['BATCH']}）",
                (
                    "- 模块尺寸：长度 "
                    f"{_format_number(module['MODULE_LENGTH'], ' mm')}，"
                    "宽度 "
                    f"{_format_number(module['MODULE_WIDTH'], ' mm')}"
                ),
                (
                    "- ASIC MF Edge HV：OUTER "
                    f"{_format_number(module['ASIC_MF_EDGE_OUTER_HV'], ' mm')}，"
                    "CENTER "
                    f"{_format_number(module['ASIC_MF_EDGE_CENTER_HV'], ' mm')}"
                ),
                (
                    "- ASIC MF Edge LV：OUTER "
                    f"{_format_number(module['ASIC_MF_EDGE_OUTER_LV'], ' mm')}，"
                    "CENTER "
                    f"{_format_number(module['ASIC_MF_EDGE_CENTER_LV'], ' mm')}"
                ),
            ]
        )

    return "\n".join(lines)


def _format_dimension_statistics(data: dict[str, Any]) -> str:
    statistics = data["statistics"]
    length = statistics["MODULE_LENGTH"]
    width = statistics["MODULE_WIDTH"]

    return (
        f"共统计 **{statistics['MODULE_COUNT']}** 个模块。\n\n"
        "模块长度的平均值为 "
        f"**{_format_number(length['MEAN'], ' mm')}**，"
        f"标准差为 {_format_number(length['STD'], ' mm')}，"
        "范围为 "
        f"{_format_number(length['MIN'], ' mm')} 至 "
        f"{_format_number(length['MAX'], ' mm')}；"
        "模块宽度的平均值为 "
        f"**{_format_number(width['MEAN'], ' mm')}**，"
        f"标准差为 {_format_number(width['STD'], ' mm')}，"
        "范围为 "
        f"{_format_number(width['MIN'], ' mm')} 至 "
        f"{_format_number(width['MAX'], ' mm')}。"
    )


def format_tool_result(result: ToolResult) -> str:
    if result.tool_name == "get_module_data":
        return _format_module_data(result.data)

    if (
        result.tool_name == "get_statistics"
        and result.data["statistics_type"] == "dimension_summary"
    ):
        return _format_dimension_statistics(result.data)

    raise ValueError(f"暂不支持格式化工具结果: {result.tool_name}")
