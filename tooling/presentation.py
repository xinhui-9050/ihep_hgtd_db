from __future__ import annotations

from typing import Any

from .registry import ToolResult


def format_pass_indicator(value: bool | None) -> str:
    if value is True:
        return "✅"
    if value is False:
        return "❌"
    return ""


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


def _format_asic_statistics(data: dict[str, Any]) -> str:
    lines = [f"共计算 **{len(data['module_ids'])}** 个模块的 ASIC MF Edge 指标。"]

    for serial_number in data["module_ids"]:
        metrics = data["statistics"][serial_number]
        lines.extend(
            [
                "",
                f"**{serial_number}**（Batch {metrics['BATCH']}）",
                (
                    "- HV：平均值 "
                    f"{_format_number(metrics['HV']['MEAN'], ' mm')}，"
                    "差值 "
                    f"{_format_number(metrics['HV']['DIFFERENCE'], ' mm')}"
                ),
                (
                    "- LV：平均值 "
                    f"{_format_number(metrics['LV']['MEAN'], ' mm')}，"
                    "差值 "
                    f"{_format_number(metrics['LV']['DIFFERENCE'], ' mm')}"
                ),
            ]
        )

    return "\n".join(lines)


def _format_plot_result(data: dict[str, Any]) -> str:
    plot_names = {
        "module_dimensions": "模块长宽分布图",
        "dimension_histograms": "模块长宽直方图",
        "asic_mf_edge": "ASIC MF Edge 分布图",
    }
    plot_name = plot_names[data["plot_type"]]
    return f"已为 **{data['module_count']}** 个模块生成{plot_name}。"


def _format_module_selection(data: dict[str, Any]) -> str:
    module_ids = data["module_ids"]

    if not module_ids:
        return "没有找到满足选择条件的模块，当前选择已清空。"

    serial_numbers = "、".join(module_ids)
    return (
        f"已选择 **{data['module_count']}** 个模块：\n\n"
        f"{serial_numbers}"
    )


def format_tool_result(result: ToolResult) -> str:
    if result.tool_name == "select_modules":
        return _format_module_selection(result.data)

    if result.tool_name == "get_module_data":
        return _format_module_data(result.data)

    if (
        result.tool_name == "get_statistics"
        and result.data["statistics_type"] == "dimension_summary"
    ):
        return _format_dimension_statistics(result.data)

    if (
        result.tool_name == "get_statistics"
        and result.data["statistics_type"] == "asic_mf_edge_metrics"
    ):
        return _format_asic_statistics(result.data)

    if result.tool_name == "create_plot":
        return _format_plot_result(result.data)

    raise ValueError(f"暂不支持格式化工具结果: {result.tool_name}")
