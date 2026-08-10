from types import SimpleNamespace

import pandas as pd
import pytest

from llm_adapter.ollama_client import OllamaConfig, load_ollama_config
from llm_adapter.tool_router import (
    LLMRequestError,
    get_ollama_tool_definitions,
    run_natural_language_request,
    select_tool_call,
)


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)

        if self.error is not None:
            raise self.error

        return self.response


def make_response(tool_calls=None, content=""):
    return SimpleNamespace(
        message=SimpleNamespace(
            tool_calls=tool_calls or [],
            content=content,
        )
    )


def make_tool_call(name, arguments):
    return SimpleNamespace(
        function=SimpleNamespace(
            name=name,
            arguments=arguments,
        )
    )


def make_test_data():
    return pd.DataFrame(
        {
            "SERIAL_NUMBER": ["M001", "M002"],
            "BATCH": ["1", "1"],
            "MODULE_LENGTH": [22.30, 22.34],
            "MODULE_WIDTH": [40.40, 40.44],
            "ASIC_MF_EDGE_OUTER_HV": [2.20, 2.30],
            "ASIC_MF_EDGE_CENTER_HV": [2.00, 2.10],
            "ASIC_MF_EDGE_OUTER_LV": [2.10, 2.20],
            "ASIC_MF_EDGE_CENTER_LV": [1.90, 2.00],
        }
    )


def test_ollama_tool_definitions_use_pydantic_schemas():
    definitions = get_ollama_tool_definitions()

    assert [definition["function"]["name"] for definition in definitions] == [
        "select_modules",
        "get_module_data",
        "get_statistics",
        "create_plot",
    ]
    assert all(
        definition["type"] == "function"
        and definition["function"]["parameters"]["type"] == "object"
        for definition in definitions
    )


def test_select_tool_call_returns_validated_arguments():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "get_statistics",
                    {
                        "module_ids": ["M002", "M001"],
                        "statistics_type": "dimension_summary",
                    },
                )
            ]
        )
    )
    config = OllamaConfig(model="test-model")

    tool_call = select_tool_call(
        "计算所选模块的长宽统计",
        ["M002", "M001"],
        client=client,
        config=config,
    )

    assert tool_call.name == "get_statistics"
    assert tool_call.arguments == {
        "module_ids": ["M002", "M001"],
        "statistics_type": "dimension_summary",
    }
    assert client.calls[0]["model"] == "test-model"
    assert client.calls[0]["stream"] is False
    assert client.calls[0]["options"] == {
        "num_ctx": 4096,
        "num_predict": 256,
    }
    assert "M002" in client.calls[0]["messages"][0]["content"]
    assert "直方图" in client.calls[0]["messages"][0]["content"]
    assert "serial_number_range" in client.calls[0]["messages"][0]["content"]


def test_run_natural_language_request_executes_selected_tool():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "get_module_data",
                    {"module_ids": ["M002", "M001"]},
                )
            ]
        )
    )

    execution = run_natural_language_request(
        make_test_data(),
        "查看所选模块数据",
        ["M002", "M001"],
        client=client,
        config=OllamaConfig(),
    )

    assert execution.tool_call.name == "get_module_data"
    assert list(execution.tool_result.data["modules"]) == ["M002", "M001"]


def test_empty_request_is_rejected_before_model_call():
    client = FakeClient()

    with pytest.raises(LLMRequestError, match="需求不能为空"):
        select_tool_call(
            "   ",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )

    assert client.calls == []


def test_natural_language_can_select_without_manual_selection():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "serial_number_range",
                        "start_suffix": 1,
                        "end_suffix": 2,
                    },
                )
            ]
        )
    )

    tool_call = select_tool_call(
        "选择1-2号模块",
        [],
        available_module_ids=["M001", "M002"],
        client=client,
        config=OllamaConfig(),
    )

    assert tool_call.name == "select_modules"
    assert tool_call.arguments == {
        "selection_type": "serial_number_range",
        "module_ids": [],
        "start_suffix": 1,
        "end_suffix": 2,
        "conditions": [],
        "condition_match": "all",
    }


def test_no_available_modules_is_rejected():
    with pytest.raises(LLMRequestError, match="没有可供选择的模块"):
        select_tool_call(
            "查看模块数据",
            [],
            client=FakeClient(),
            config=OllamaConfig(),
        )


def test_no_tool_call_returns_model_explanation():
    client = FakeClient(make_response(content="当前工具不能删除数据"))

    with pytest.raises(
        LLMRequestError,
        match="当前工具不能删除数据",
    ):
        select_tool_call(
            "删除模块",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_multiple_tool_calls_are_rejected():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "get_module_data",
                    {"module_ids": ["M001"]},
                ),
                make_tool_call(
                    "create_plot",
                    {
                        "module_ids": ["M001"],
                        "plot_type": "module_dimensions",
                    },
                ),
            ]
        )
    )

    with pytest.raises(LLMRequestError, match="只允许调用一个工具"):
        select_tool_call(
            "查看数据并画图",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_unknown_tool_is_rejected():
    client = FakeClient(
        make_response(
            [make_tool_call("delete_module", {"module_ids": ["M001"]})]
        )
    )

    with pytest.raises(LLMRequestError, match="未知工具"):
        select_tool_call(
            "删除模块",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_invalid_arguments_are_rejected():
    client = FakeClient(
        make_response(
            [make_tool_call("get_module_data", {"module_ids": []})]
        )
    )

    with pytest.raises(LLMRequestError, match="参数未通过校验"):
        select_tool_call(
            "查看模块数据",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_unselected_module_is_rejected():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "get_module_data",
                    {"module_ids": ["M999"]},
                )
            ]
        )
    )

    with pytest.raises(LLMRequestError, match="不允许使用的模块: M999"):
        select_tool_call(
            "查看模块数据",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_selection_tool_can_use_available_unselected_module():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "serial_numbers",
                        "module_ids": ["M002"],
                    },
                )
            ]
        )
    )

    tool_call = select_tool_call(
        "选择M002",
        ["M001"],
        available_module_ids=["M001", "M002"],
        client=client,
        config=OllamaConfig(),
    )

    assert tool_call.name == "select_modules"
    assert tool_call.arguments["module_ids"] == ["M002"]


def test_run_selection_request_executes_condition_filter():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "conditions",
                        "conditions": [
                            {
                                "field": "MODULE_LENGTH",
                                "operator": "gt",
                                "value": 22.31,
                            }
                        ],
                    },
                )
            ]
        )
    )

    execution = run_natural_language_request(
        make_test_data(),
        "选择长度大于22.31的模块",
        [],
        client=client,
        config=OllamaConfig(),
    )

    assert execution.tool_call.name == "select_modules"
    assert execution.tool_result.data["module_ids"] == ["M002"]


def test_explicit_or_forces_any_condition_match():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "conditions",
                        "conditions": [
                            {
                                "field": "BATCH",
                                "operator": "eq",
                                "value": "1",
                            }
                        ],
                        "condition_match": "all",
                    },
                )
            ]
        )
    )

    tool_call = select_tool_call(
        "选择BATCH为1或者BATCH为4的模块",
        [],
        available_module_ids=["M001", "M002"],
        client=client,
        config=OllamaConfig(),
    )

    assert tool_call.arguments["condition_match"] == "any"
    assert tool_call.arguments["conditions"] == [
        {
            "field": "BATCH",
            "operator": "eq",
            "value": "1",
            "upper_value": None,
        },
        {
            "field": "BATCH",
            "operator": "eq",
            "value": "4",
            "upper_value": None,
        },
    ]


def test_split_between_conditions_are_merged():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "conditions",
                        "conditions": [
                            {
                                "field": "ASIC_MF_EDGE_HV_MEAN",
                                "operator": "between",
                                "value": 2.1,
                            },
                            {
                                "field": "ASIC_MF_EDGE_HV_MEAN",
                                "operator": "between",
                                "upper_value": 2.2,
                            },
                        ],
                        "condition_match": "all",
                    },
                )
            ]
        )
    )

    tool_call = select_tool_call(
        "选择ASIC MF Edge HV平均值在2.1到2.2 mm之间的模块",
        [],
        available_module_ids=["M001", "M002"],
        client=client,
        config=OllamaConfig(),
    )

    assert tool_call.arguments["conditions"] == [
        {
            "field": "ASIC_MF_EDGE_HV_MEAN",
            "operator": "between",
            "value": 2.1,
            "upper_value": 2.2,
        }
    ]


@pytest.mark.parametrize(
    ("request_text", "selected_module_ids"),
    [
        ("选择20-23号模块并画长宽图", []),
        ("查看数据并画直方图", ["M001", "M002"]),
    ],
)
def test_compound_actions_are_rejected_before_model(
    request_text,
    selected_module_ids,
):
    client = FakeClient()

    with pytest.raises(LLMRequestError, match="只允许调用一个工具"):
        select_tool_call(
            request_text,
            selected_module_ids,
            available_module_ids=["M001", "M002"],
            client=client,
            config=OllamaConfig(),
        )

    assert client.calls == []


def test_vague_numeric_filter_is_rejected_before_model():
    client = FakeClient()

    with pytest.raises(LLMRequestError, match="必须提供明确阈值"):
        select_tool_call(
            "选择长度很好的模块",
            [],
            available_module_ids=["M001", "M002"],
            client=client,
            config=OllamaConfig(),
        )

    assert client.calls == []


def test_model_cannot_invent_numeric_filter_value():
    client = FakeClient(
        make_response(
            [
                make_tool_call(
                    "select_modules",
                    {
                        "selection_type": "conditions",
                        "conditions": [
                            {
                                "field": "MODULE_LENGTH",
                                "operator": "gt",
                                "value": 100.0,
                            }
                        ],
                    },
                )
            ]
        )
    )

    with pytest.raises(LLMRequestError, match="用户未提供的数值"):
        select_tool_call(
            "选择长度大于22.31的模块",
            [],
            available_module_ids=["M001", "M002"],
            client=client,
            config=OllamaConfig(),
        )


def test_connection_error_is_wrapped():
    client = FakeClient(error=ConnectionError("unavailable"))

    with pytest.raises(LLMRequestError, match="无法连接本地 Ollama"):
        select_tool_call(
            "查看模块数据",
            ["M001"],
            client=client,
            config=OllamaConfig(),
        )


def test_load_ollama_config_from_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:9999")
    monkeypatch.setenv("OLLAMA_MODEL", "another-model")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "2048")
    monkeypatch.setenv("OLLAMA_NUM_PREDICT", "128")
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "1m")

    config = load_ollama_config()

    assert config == OllamaConfig(
        host="http://localhost:9999",
        model="another-model",
        num_ctx=2048,
        num_predict=128,
        keep_alive="1m",
    )


def test_invalid_environment_integer_is_rejected(monkeypatch):
    monkeypatch.setenv("OLLAMA_NUM_CTX", "large")

    with pytest.raises(ValueError, match="OLLAMA_NUM_CTX must be an integer"):
        load_ollama_config()
