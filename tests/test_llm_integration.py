import os

import pytest

from llm_adapter.tool_router import select_tool_call


AVAILABLE_MODULE_IDS = [
    f"20WMOHP10000{suffix:02d}"
    for suffix in range(15, 28)
]


@pytest.mark.parametrize(
    ("request_text", "expected_name", "expected_arguments"),
    [
        (
            "查看所选模块的数据",
            "get_module_data",
            {},
        ),
        (
            "计算所选模块的长宽统计",
            "get_statistics",
            {"statistics_type": "dimension_summary"},
        ),
        (
            "计算所选模块的 ASIC MF Edge 指标",
            "get_statistics",
            {"statistics_type": "asic_mf_edge_metrics"},
        ),
        (
            "画出所选模块的长宽分布",
            "create_plot",
            {"plot_type": "module_dimensions", "bins": 20},
        ),
        (
            "画出所选模块的长宽直方图",
            "create_plot",
            {"plot_type": "dimension_histograms", "bins": 20},
        ),
        (
            "画出所选模块的 ASIC MF Edge 分布",
            "create_plot",
            {"plot_type": "asic_mf_edge", "bins": 20},
        ),
    ],
)
def test_local_qwen_selects_supported_tool(
    request_text,
    expected_name,
    expected_arguments,
):
    if os.getenv("RUN_OLLAMA_INTEGRATION") != "1":
        pytest.skip("set RUN_OLLAMA_INTEGRATION=1 to use local Ollama")

    module_id = "20WMOHP1000020"
    tool_call = select_tool_call(
        request_text,
        [module_id],
    )

    assert tool_call.name == expected_name
    assert tool_call.arguments == {
        "module_ids": [module_id],
        **expected_arguments,
    }


@pytest.mark.parametrize(
    ("request_text", "expected_arguments"),
    [
        (
            "选择20号模块",
            {
                "selection_type": "serial_number_range",
                "module_ids": [],
                "start_suffix": 20,
                "end_suffix": 20,
                "conditions": [],
                "condition_match": "all",
            },
        ),
        (
            "选择20-23号模块",
            {
                "selection_type": "serial_number_range",
                "module_ids": [],
                "start_suffix": 20,
                "end_suffix": 23,
                "conditions": [],
                "condition_match": "all",
            },
        ),
        (
            "选择所有模块",
            {
                "selection_type": "all",
                "module_ids": [],
                "start_suffix": None,
                "end_suffix": None,
                "conditions": [],
                "condition_match": "all",
            },
        ),
        (
            "选择模块长度大于22.31 mm的模块",
            {
                "selection_type": "conditions",
                "module_ids": [],
                "start_suffix": None,
                "end_suffix": None,
                "conditions": [
                    {
                        "field": "MODULE_LENGTH",
                        "operator": "gt",
                        "value": 22.31,
                        "upper_value": None,
                    }
                ],
                "condition_match": "all",
            },
        ),
        (
            "选择所有Good for loading的模块",
            {
                "selection_type": "conditions",
                "module_ids": [],
                "start_suffix": None,
                "end_suffix": None,
                "conditions": [
                    {
                        "field": "LOADING_STATUS",
                        "operator": "eq",
                        "value": "GOOD_FOR_LOADING",
                        "upper_value": None,
                    }
                ],
                "condition_match": "all",
            },
        ),
    ],
)
def test_local_qwen_selects_modules(
    request_text,
    expected_arguments,
):
    if os.getenv("RUN_OLLAMA_INTEGRATION") != "1":
        pytest.skip("set RUN_OLLAMA_INTEGRATION=1 to use local Ollama")

    tool_call = select_tool_call(
        request_text,
        [],
        available_module_ids=AVAILABLE_MODULE_IDS,
        selectable_fields=[
            "SERIAL_NUMBER",
            "BATCH",
            "MODULE_LENGTH",
            "MODULE_WIDTH",
            "LOADING_STATUS",
        ],
    )

    assert tool_call.name == "select_modules"

    if request_text == "选择20号模块":
        if tool_call.arguments["selection_type"] == "serial_numbers":
            assert tool_call.arguments["module_ids"] == [
                "20WMOHP1000020"
            ]
        else:
            assert tool_call.arguments["selection_type"] == (
                "serial_number_range"
            )
            assert tool_call.arguments["start_suffix"] == 20
            assert tool_call.arguments["end_suffix"] == 20
        return

    assert tool_call.arguments == expected_arguments
