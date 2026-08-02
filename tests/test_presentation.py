from metrology.presentation import format_tool_result
from metrology.tools import ToolResult


def test_format_module_data():
    result = ToolResult(
        tool_name="get_module_data",
        data={
            "module_count": 1,
            "modules": {
                "M001": {
                    "SERIAL_NUMBER": "M001",
                    "BATCH": "1",
                    "MODULE_LENGTH": 22.3,
                    "MODULE_WIDTH": 40.4,
                    "ASIC_MF_EDGE_OUTER_HV": 2.2,
                    "ASIC_MF_EDGE_CENTER_HV": 2.0,
                    "ASIC_MF_EDGE_OUTER_LV": None,
                    "ASIC_MF_EDGE_CENTER_LV": 1.9,
                }
            },
        },
    )

    text = format_tool_result(result)

    assert "共查询到 **1** 个模块" in text
    assert "**M001**（Batch 1）" in text
    assert "长度 22.3000 mm" in text
    assert "OUTER 缺失" in text


def test_format_dimension_statistics():
    result = ToolResult(
        tool_name="get_statistics",
        data={
            "statistics_type": "dimension_summary",
            "statistics": {
                "MODULE_COUNT": 2,
                "MODULE_LENGTH": {
                    "MEAN": 22.32,
                    "STD": 0.02,
                    "MIN": 22.30,
                    "MAX": 22.34,
                },
                "MODULE_WIDTH": {
                    "MEAN": 40.42,
                    "STD": 0.02,
                    "MIN": 40.40,
                    "MAX": 40.44,
                },
            },
        },
    )

    text = format_tool_result(result)

    assert "共统计 **2** 个模块" in text
    assert "**22.3200 mm**" in text
    assert "**40.4200 mm**" in text
