import os

import pytest

from metrology.llm import select_tool_call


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
