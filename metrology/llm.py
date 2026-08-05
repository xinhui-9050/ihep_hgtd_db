import json
import os
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import pandas as pd
from ollama import Client, ResponseError
from pydantic import ValidationError

from .tools import (
    ASIC_DERIVED_SELECTION_FIELDS,
    TOOL_REGISTRY,
    ToolResult,
    execute_tool,
    get_tool_definitions,
)


DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct"
DEFAULT_NUM_CTX = 4096
DEFAULT_NUM_PREDICT = 256
DEFAULT_KEEP_ALIVE = "5m"
DEFAULT_TIMEOUT_SECONDS = 120.0


class LLMRequestError(RuntimeError):
    pass


class OllamaChatClient(Protocol):
    def chat(self, **kwargs: Any) -> Any:
        pass


@dataclass(frozen=True)
class OllamaConfig:
    host: str = DEFAULT_OLLAMA_HOST
    model: str = DEFAULT_OLLAMA_MODEL
    num_ctx: int = DEFAULT_NUM_CTX
    num_predict: int = DEFAULT_NUM_PREDICT
    keep_alive: str = DEFAULT_KEEP_ALIVE
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


@dataclass(frozen=True)
class LLMToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMExecutionResult:
    request: str
    tool_call: LLMToolCall
    tool_result: ToolResult


def _positive_integer_from_environment(
    name: str,
    default: int,
) -> int:
    raw_value = os.getenv(name)

    if raw_value is None:
        return default

    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error

    if value < 1:
        raise ValueError(f"{name} must be greater than zero")

    return value


def load_ollama_config() -> OllamaConfig:
    return OllamaConfig(
        host=os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST),
        model=os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
        num_ctx=_positive_integer_from_environment(
            "OLLAMA_NUM_CTX",
            DEFAULT_NUM_CTX,
        ),
        num_predict=_positive_integer_from_environment(
            "OLLAMA_NUM_PREDICT",
            DEFAULT_NUM_PREDICT,
        ),
        keep_alive=os.getenv(
            "OLLAMA_KEEP_ALIVE",
            DEFAULT_KEEP_ALIVE,
        ),
    )


def create_ollama_client(
    config: OllamaConfig | None = None,
) -> Client:
    resolved_config = config or load_ollama_config()
    return Client(
        host=resolved_config.host,
        trust_env=False,
        timeout=resolved_config.timeout_seconds,
    )


def get_ollama_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": definition["name"],
                "description": definition["description"],
                "parameters": definition["input_schema"],
            },
        }
        for definition in get_tool_definitions()
    ]


def _build_system_message(
    module_ids: list[str],
    available_module_ids: list[str],
    selectable_fields: list[str],
) -> str:
    selected_modules = json.dumps(module_ids, ensure_ascii=False)
    available_modules = json.dumps(
        available_module_ids,
        ensure_ascii=False,
    )
    fields = json.dumps(selectable_fields, ensure_ascii=False)
    return (
        "You select exactly one metrology tool for the user's request. "
        "Do not calculate measurements, statistics, or loading decisions. "
        f"The frontend-selected module IDs are: {selected_modules}. "
        f"All available module IDs are: {available_modules}. "
        "For get_module_data, get_statistics, and create_plot, every "
        "module_ids argument must use exact values from the frontend-selected "
        "list. "
        "If the user refers to selected modules, use the complete list in "
        "the same order. Never invent, shorten, or reformat a module ID. "
        "Use select_modules only when the user asks to select, filter, or "
        "replace the active module selection. For one or more named modules, "
        "use selection_type serial_numbers and exact complete IDs from the "
        "available list. For a request such as 20-23号, use "
        "serial_number_range with inclusive start_suffix 20 and end_suffix "
        "23. For a single short number such as 20号, prefer serial_numbers "
        "with the exact complete available ID ending in 20; if using a range, "
        "set both suffix bounds to 20. For 所有模块, use selection_type all. "
        "For condition filtering, "
        "use selection_type conditions; condition_match all means AND and "
        "any means OR. Valid condition fields are: "
        f"{fields}. Do not invent a condition field. Use eq for 等于, gt/ge "
        "for 大于/大于等于, lt/le for 小于/小于等于, and inclusive between "
        "for 在范围内. LOADING_STATUS values are GOOD_FOR_LOADING, "
        "NOT_GOOD_FOR_LOADING, and UNKNOWN. "
        "For Chinese plot requests, use module_dimensions for 长宽分布 or "
        "每个模块的长宽. Use dimension_histograms only when the request "
        "explicitly says 直方图 or histogram. "
        "If the request needs more than one tool, or no available tool can "
        "satisfy it, do not call a tool and briefly explain why."
    )


def _validate_model_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    selected_module_ids: list[str],
    available_module_ids: list[str],
) -> LLMToolCall:
    if tool_name not in TOOL_REGISTRY:
        raise LLMRequestError(f"模型选择了未知工具: {tool_name}")

    specification = TOOL_REGISTRY[tool_name]

    try:
        parsed_arguments = specification.arguments_model.model_validate(
            arguments
        )
    except ValidationError as error:
        raise LLMRequestError("模型返回的工具参数未通过校验") from error

    normalized_arguments = parsed_arguments.model_dump()
    allowed_module_ids = (
        available_module_ids
        if tool_name == "select_modules"
        else selected_module_ids
    )
    unexpected_module_ids = [
        module_id
        for module_id in normalized_arguments.get("module_ids", [])
        if module_id not in allowed_module_ids
    ]

    if unexpected_module_ids:
        raise LLMRequestError(
            "模型返回了不允许使用的模块: "
            f"{', '.join(unexpected_module_ids)}"
        )

    return LLMToolCall(
        name=tool_name,
        arguments=normalized_arguments,
    )


def select_tool_call(
    request: str,
    module_ids: list[str],
    *,
    available_module_ids: list[str] | None = None,
    selectable_fields: list[str] | None = None,
    client: OllamaChatClient | None = None,
    config: OllamaConfig | None = None,
) -> LLMToolCall:
    normalized_request = request.strip()

    if not normalized_request:
        raise LLMRequestError("需求不能为空")

    resolved_available_module_ids = (
        available_module_ids
        if available_module_ids is not None
        else module_ids
    )

    if not resolved_available_module_ids:
        raise LLMRequestError("当前没有可供选择的模块")

    resolved_selectable_fields = selectable_fields or [
        "SERIAL_NUMBER",
        "BATCH",
        "MODULE_LENGTH",
        "MODULE_WIDTH",
        "ASIC_MF_EDGE_HV_MEAN",
        "ASIC_MF_EDGE_HV_DIFFERENCE",
        "ASIC_MF_EDGE_LV_MEAN",
        "ASIC_MF_EDGE_LV_DIFFERENCE",
        "LOADING_STATUS",
    ]

    resolved_config = config or load_ollama_config()
    resolved_client = client or create_ollama_client(resolved_config)

    try:
        response = resolved_client.chat(
            model=resolved_config.model,
            messages=[
                {
                    "role": "system",
                    "content": _build_system_message(
                        module_ids,
                        resolved_available_module_ids,
                        resolved_selectable_fields,
                    ),
                },
                {
                    "role": "user",
                    "content": normalized_request,
                },
            ],
            tools=get_ollama_tool_definitions(),
            stream=False,
            keep_alive=resolved_config.keep_alive,
            options={
                "num_ctx": resolved_config.num_ctx,
                "num_predict": resolved_config.num_predict,
            },
        )
    except (ConnectionError, httpx.HTTPError, ResponseError) as error:
        raise LLMRequestError(
            "无法连接本地 Ollama 服务或模型请求失败"
        ) from error

    tool_calls = response.message.tool_calls or []

    if not tool_calls:
        explanation = (response.message.content or "").strip()
        message = "模型没有选择可用工具"

        if explanation:
            message = f"{message}: {explanation}"

        raise LLMRequestError(message)

    if len(tool_calls) != 1:
        raise LLMRequestError("当前一次需求只允许调用一个工具")

    function = tool_calls[0].function
    return _validate_model_tool_call(
        function.name,
        dict(function.arguments or {}),
        module_ids,
        resolved_available_module_ids,
    )


def run_natural_language_request(
    df: pd.DataFrame,
    request: str,
    module_ids: list[str],
    *,
    available_module_ids: list[str] | None = None,
    client: OllamaChatClient | None = None,
    config: OllamaConfig | None = None,
) -> LLMExecutionResult:
    resolved_available_module_ids = (
        available_module_ids
        if available_module_ids is not None
        else df["SERIAL_NUMBER"].astype(str).drop_duplicates().tolist()
    )
    selectable_fields = list(df.columns) + sorted(
        ASIC_DERIVED_SELECTION_FIELDS | {"LOADING_STATUS"}
    )
    tool_call = select_tool_call(
        request,
        module_ids,
        available_module_ids=resolved_available_module_ids,
        selectable_fields=selectable_fields,
        client=client,
        config=config,
    )
    tool_result = execute_tool(
        df,
        tool_call.name,
        tool_call.arguments,
    )
    return LLMExecutionResult(
        request=request.strip(),
        tool_call=tool_call,
        tool_result=tool_result,
    )
