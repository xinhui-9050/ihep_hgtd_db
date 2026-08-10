from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import pandas as pd
from ollama import ResponseError
from pydantic import ValidationError

from tooling.registry import (
    ASIC_DERIVED_SELECTION_FIELDS,
    TOOL_REGISTRY,
    ToolResult,
    execute_tool,
    get_tool_definitions,
)
from .ollama_client import (
    OllamaConfig,
    create_ollama_client,
    load_ollama_config,
)


class LLMRequestError(RuntimeError):
    pass


class OllamaChatClient(Protocol):
    def chat(self, **kwargs: Any) -> Any:
        pass


@dataclass(frozen=True)
class LLMToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMExecutionResult:
    request: str
    tool_call: LLMToolCall
    tool_result: ToolResult


_NUMBER_PATTERN = re.compile(r"(?<![\d.])[-+]?\d+(?:\.\d+)?")
_EXPLICIT_OR_PATTERN = re.compile(
    r"或者|或是|或|任一|任意一个|\bor\b",
    flags=re.IGNORECASE,
)
_MULTI_ACTION_CONNECTOR_PATTERN = re.compile(
    r"并且|并|同时|然后|以及|\band\b",
    flags=re.IGNORECASE,
)


def _extract_request_numbers(request: str) -> list[float]:
    return [float(value) for value in _NUMBER_PATTERN.findall(request)]


def _request_action_families(request: str) -> set[str]:
    lowered = request.lower()
    families = set()

    if re.search(r"选择|筛选|过滤|选出", lowered):
        families.add("selection")

    if re.search(r"(?:查看|查询|显示).*(?:数据|测量)", lowered):
        families.add("data")

    if re.search(
        r"统计|计算.*(?:统计|平均|均值|指标|标准差)",
        lowered,
    ):
        families.add("statistics")

    if re.search(r"画|绘|直方图|分布图|histogram|plot", lowered):
        families.add("plot")

    return families


def _validate_request_before_model(request: str) -> None:
    if (
        _MULTI_ACTION_CONNECTOR_PATTERN.search(request)
        and len(_request_action_families(request)) > 1
    ):
        raise LLMRequestError(
            "当前一次需求只允许调用一个工具，请拆分后分别提交"
        )

    asks_for_selection = re.search(r"选择|筛选|过滤|选出", request)
    mentions_numeric_field = re.search(
        r"长度|宽度|平均值|均值|旋转|距离|"
        r"MODULE_LENGTH|MODULE_WIDTH|ASIC_MF_EDGE",
        request,
        flags=re.IGNORECASE,
    )
    specifies_missing_data = re.search(r"缺失|为空|非空|不缺失", request)

    if (
        asks_for_selection
        and mentions_numeric_field
        and not _extract_request_numbers(request)
        and not specifies_missing_data
    ):
        raise LLMRequestError(
            "数值筛选必须提供明确阈值，不能由模型猜测参数"
        )


def _merge_split_between_conditions(
    conditions: list[object],
) -> list[object]:
    normalized = copy.deepcopy(conditions)
    consumed: set[int] = set()
    merged: list[object] = []

    for index, condition in enumerate(normalized):
        if index in consumed:
            continue

        if not isinstance(condition, dict):
            merged.append(condition)
            continue

        if condition.get("operator") != "between":
            merged.append(condition)
            continue

        value = condition.get("value")
        upper_value = condition.get("upper_value")

        if isinstance(value, list) and len(value) == 2:
            merged.append(
                {
                    **condition,
                    "value": value[0],
                    "upper_value": value[1],
                }
            )
            continue

        if value is not None and upper_value is not None:
            merged.append(condition)
            continue

        partner_index = None

        for candidate_index, candidate in enumerate(normalized):
            if candidate_index == index or candidate_index in consumed:
                continue

            if not isinstance(candidate, dict):
                continue

            if (
                candidate.get("operator") != "between"
                or candidate.get("field") != condition.get("field")
            ):
                continue

            candidate_value = candidate.get("value")
            candidate_upper = candidate.get("upper_value")

            if (
                value is not None
                and upper_value is None
                and candidate_value is None
                and candidate_upper is not None
            ) or (
                value is None
                and upper_value is not None
                and candidate_value is not None
                and candidate_upper is None
            ):
                partner_index = candidate_index
                break

        if partner_index is None:
            merged.append(condition)
            continue

        partner = normalized[partner_index]
        consumed.add(partner_index)
        merged.append(
            {
                "field": condition.get("field"),
                "operator": "between",
                "value": (
                    value if value is not None else partner.get("value")
                ),
                "upper_value": (
                    upper_value
                    if upper_value is not None
                    else partner.get("upper_value")
                ),
            }
        )

    return merged


def _restore_repeated_or_equalities(
    request: str,
    conditions: list[object],
) -> list[object]:
    if not conditions or not all(
        isinstance(condition, dict)
        and condition.get("operator") == "eq"
        for condition in conditions
    ):
        return conditions

    fields = {
        str(condition.get("field", "")).upper()
        for condition in conditions
    }

    if len(fields) != 1:
        return conditions

    field = next(iter(fields))

    if not field or request.upper().count(field) < 2:
        return conditions

    request_numbers = _extract_request_numbers(request)

    if len(request_numbers) < 2:
        return conditions

    by_number: dict[float, dict[str, Any]] = {}

    for condition in conditions:
        raw_value = condition.get("value")

        if isinstance(raw_value, bool):
            return conditions

        try:
            numeric_value = float(raw_value)
        except (TypeError, ValueError):
            return conditions

        by_number[numeric_value] = condition

    template = conditions[0]
    template_value = template.get("value")
    restored: list[object] = []

    for number in request_numbers:
        existing = next(
            (
                condition
                for value, condition in by_number.items()
                if math.isclose(value, number, abs_tol=1e-12)
            ),
            None,
        )

        if existing is not None:
            restored.append(existing)
            continue

        if isinstance(template_value, str):
            restored_value: object = (
                str(int(number)) if number.is_integer() else str(number)
            )
        else:
            restored_value = int(number) if number.is_integer() else number

        restored.append(
            {
                **template,
                "value": restored_value,
            }
        )

    return restored


def _normalize_model_arguments(
    request: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    normalized = copy.deepcopy(arguments)

    if (
        tool_name != "select_modules"
        or normalized.get("selection_type") != "conditions"
        or not isinstance(normalized.get("conditions"), list)
    ):
        return normalized

    normalized["condition_match"] = (
        "any" if _EXPLICIT_OR_PATTERN.search(request) else "all"
    )

    if normalized["condition_match"] == "any":
        normalized["conditions"] = _restore_repeated_or_equalities(
            request,
            normalized["conditions"],
        )
    else:
        normalized["conditions"] = _merge_split_between_conditions(
            normalized["conditions"]
        )

    return normalized


def _validate_numeric_arguments_are_grounded(
    request: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> None:
    if (
        tool_name != "select_modules"
        or arguments.get("selection_type") != "conditions"
    ):
        return

    request_numbers = _extract_request_numbers(request)

    for condition in arguments.get("conditions", []):
        if not isinstance(condition, dict):
            continue

        for key in ("value", "upper_value"):
            value = condition.get(key)

            if isinstance(value, bool):
                continue

            if isinstance(value, (int, float)):
                numeric_value = float(value)
            elif isinstance(value, str) and re.fullmatch(
                r"[-+]?\d+(?:\.\d+)?",
                value.strip(),
            ):
                numeric_value = float(value)
            else:
                continue

            if not any(
                math.isclose(numeric_value, number, abs_tol=1e-12)
                for number in request_numbers
            ):
                raise LLMRequestError(
                    "模型返回了用户未提供的数值筛选参数"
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
        "any means OR. For example, BATCH 1 或者 BATCH 4 must use "
        "condition_match any. Valid condition fields are: "
        f"{fields}. Do not invent a condition field. Use eq for 等于, gt/ge "
        "for 大于/大于等于, lt/le for 小于/小于等于, and inclusive between "
        "for 在范围内. A between condition must be one condition containing "
        "both value and upper_value. Never invent a numeric threshold that "
        "is not present in the user request. LOADING_STATUS values are "
        "GOOD_FOR_LOADING, "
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
        serialized_arguments = json.dumps(arguments, ensure_ascii=False)
        raise LLMRequestError(
            "模型返回的工具参数未通过校验: "
            f"tool={tool_name}, arguments={serialized_arguments}"
        ) from error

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

    _validate_request_before_model(normalized_request)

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
    normalized_arguments = _normalize_model_arguments(
        normalized_request,
        function.name,
        dict(function.arguments or {}),
    )
    _validate_numeric_arguments_are_grounded(
        normalized_request,
        function.name,
        normalized_arguments,
    )
    return _validate_model_tool_call(
        function.name,
        normalized_arguments,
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
