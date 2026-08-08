from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import pandas as pd

from llm_adapter.ollama_client import OllamaConfig
from llm_adapter.tool_router import (
    LLMExecutionResult,
    LLMRequestError,
    OllamaChatClient,
    run_natural_language_request,
)
from tooling.presentation import format_tool_result
from tooling.registry import TOOL_REGISTRY


REQUIRED_EVALUATION_COLUMNS = [
    "case_id",
    "overall_status",
    "category",
    "priority",
    "user_request",
    "initial_selected_module_ids_json",
    "expected_outcome",
    "expected_tool",
    "accepted_arguments_json",
    "expected_module_ids_json",
    "expected_result_check",
    "actual_tool",
    "actual_arguments_json",
    "actual_module_ids_json",
    "actual_result_or_error",
    "tool_pass",
    "arguments_pass",
    "result_pass",
    "latency_seconds",
    "model",
    "run_date",
    "notes",
]


def _load_json_list(
    value: str,
    field_name: str,
    case_id: str,
) -> list[Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{case_id}: {field_name} is not valid JSON"
        ) from error

    if not isinstance(parsed, list):
        raise ValueError(f"{case_id}: {field_name} must be a JSON list")

    return parsed


def _dump_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def load_evaluation_dataset(path: str | Path) -> pd.DataFrame:
    dataset = pd.read_csv(
        path,
        encoding="utf-8-sig",
        dtype=str,
        keep_default_na=False,
    )
    missing_columns = [
        column
        for column in REQUIRED_EVALUATION_COLUMNS
        if column not in dataset.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Evaluation dataset is missing columns: {missing_columns}"
        )

    if dataset["case_id"].duplicated().any():
        duplicates = (
            dataset.loc[dataset["case_id"].duplicated(), "case_id"]
            .unique()
            .tolist()
        )
        raise ValueError(f"Duplicate evaluation case IDs: {duplicates}")

    for row in dataset.to_dict("records"):
        case_id = row["case_id"]
        outcome = row["expected_outcome"]

        if outcome not in {"TOOL_CALL", "REJECT"}:
            raise ValueError(
                f"{case_id}: expected_outcome must be TOOL_CALL or REJECT"
            )

        _load_json_list(
            row["initial_selected_module_ids_json"],
            "initial_selected_module_ids_json",
            case_id,
        )
        _load_json_list(
            row["expected_module_ids_json"],
            "expected_module_ids_json",
            case_id,
        )

        if outcome == "REJECT":
            if row["expected_tool"] or row["accepted_arguments_json"]:
                raise ValueError(
                    f"{case_id}: rejected cases cannot define a tool"
                )
            continue

        tool_name = row["expected_tool"]

        if tool_name not in TOOL_REGISTRY:
            raise ValueError(f"{case_id}: unknown expected tool {tool_name}")

        variants = _load_json_list(
            row["accepted_arguments_json"],
            "accepted_arguments_json",
            case_id,
        )

        if not variants:
            raise ValueError(
                f"{case_id}: TOOL_CALL requires accepted arguments"
            )

        for arguments in variants:
            TOOL_REGISTRY[tool_name].arguments_model.model_validate(arguments)

    return dataset[REQUIRED_EVALUATION_COLUMNS].copy()


def validate_evaluation_module_ids(
    dataset: pd.DataFrame,
    available_module_ids: list[str],
) -> None:
    available = set(available_module_ids)

    for row in dataset.to_dict("records"):
        case_id = row["case_id"]

        for field_name in (
            "initial_selected_module_ids_json",
            "expected_module_ids_json",
        ):
            module_ids = _load_json_list(
                row[field_name],
                field_name,
                case_id,
            )
            unknown = [
                module_id
                for module_id in module_ids
                if module_id not in available
            ]

            if unknown:
                raise ValueError(
                    f"{case_id}: unknown module IDs in {field_name}: "
                    f"{unknown}"
                )


def filter_evaluation_dataset(
    dataset: pd.DataFrame,
    *,
    case_ids: list[str] | None = None,
    priorities: list[str] | None = None,
    categories: list[str] | None = None,
) -> pd.DataFrame:
    selected = dataset.copy()

    if case_ids:
        unknown_case_ids = [
            case_id
            for case_id in case_ids
            if case_id not in set(dataset["case_id"])
        ]

        if unknown_case_ids:
            raise ValueError(f"Unknown evaluation case IDs: {unknown_case_ids}")

        order = {
            case_id: position
            for position, case_id in enumerate(case_ids)
        }
        selected = (
            selected[selected["case_id"].isin(case_ids)]
            .assign(_CASE_ORDER=lambda frame: frame["case_id"].map(order))
            .sort_values("_CASE_ORDER", kind="stable")
            .drop(columns="_CASE_ORDER")
        )

    if priorities:
        selected = selected[selected["priority"].isin(priorities)]

    if categories:
        selected = selected[selected["category"].isin(categories)]

    if selected.empty:
        raise ValueError("No evaluation cases match the requested filters")

    return selected.reset_index(drop=True)


def arguments_match(
    tool_name: str,
    actual_arguments: dict[str, Any],
    accepted_arguments: list[dict[str, Any]],
) -> bool:
    specification = TOOL_REGISTRY[tool_name]
    normalized_actual = specification.arguments_model.model_validate(
        actual_arguments
    ).model_dump()

    for accepted in accepted_arguments:
        normalized_accepted = specification.arguments_model.model_validate(
            accepted
        ).model_dump()

        if normalized_actual == normalized_accepted:
            return True

    return False


def _execution_module_ids(execution: LLMExecutionResult) -> list[str]:
    if execution.tool_call.name == "select_modules":
        return list(execution.tool_result.data["module_ids"])

    return list(execution.tool_call.arguments.get("module_ids", []))


def _execution_result_is_valid(
    execution: LLMExecutionResult,
    expected_module_ids: list[str],
) -> bool:
    tool_name = execution.tool_call.name
    data = execution.tool_result.data

    if _execution_module_ids(execution) != expected_module_ids:
        return False

    if tool_name == "select_modules":
        return (
            data["module_ids"] == expected_module_ids
            and data["module_count"] == len(expected_module_ids)
        )

    if tool_name == "get_module_data":
        return (
            list(data["modules"]) == expected_module_ids
            and data["module_count"] == len(expected_module_ids)
        )

    if tool_name == "get_statistics":
        if data["module_ids"] != expected_module_ids:
            return False

        if data["statistics_type"] == "dimension_summary":
            return data["statistics"]["MODULE_COUNT"] == len(
                expected_module_ids
            )

        return list(data["statistics"]) == expected_module_ids

    if tool_name == "create_plot":
        return (
            execution.tool_result.figure is not None
            and data["module_ids"] == expected_module_ids
            and data["module_count"] == len(expected_module_ids)
            and data["plot_type"]
            == execution.tool_call.arguments["plot_type"]
        )

    return False


def _pass_text(value: bool) -> str:
    return "TRUE" if value else "FALSE"


def _is_infrastructure_error(error: Exception) -> bool:
    return isinstance(error, LLMRequestError) and (
        "无法连接本地 Ollama" in str(error)
    )


def evaluate_case(
    df: pd.DataFrame,
    case: dict[str, str],
    *,
    available_module_ids: list[str],
    client: OllamaChatClient,
    config: OllamaConfig,
    run_number: int = 1,
) -> dict[str, object]:
    result: dict[str, object] = dict(case)
    result["run_number"] = run_number
    result["actual_tool"] = ""
    result["actual_arguments_json"] = ""
    result["actual_module_ids_json"] = "[]"
    result["actual_result_or_error"] = ""
    result["tool_pass"] = ""
    result["arguments_pass"] = ""
    result["result_pass"] = ""
    result["overall_status"] = "NOT_RUN"
    result["model"] = config.model
    result["run_date"] = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )

    initial_module_ids = _load_json_list(
        case["initial_selected_module_ids_json"],
        "initial_selected_module_ids_json",
        case["case_id"],
    )
    expected_module_ids = _load_json_list(
        case["expected_module_ids_json"],
        "expected_module_ids_json",
        case["case_id"],
    )
    started_at = perf_counter()
    execution = None

    try:
        execution = run_natural_language_request(
            df,
            case["user_request"],
            initial_module_ids,
            available_module_ids=available_module_ids,
            client=client,
            config=config,
        )
        actual_module_ids = _execution_module_ids(execution)
        result["actual_tool"] = execution.tool_call.name
        result["actual_arguments_json"] = _dump_json(
            execution.tool_call.arguments
        )
        result["actual_module_ids_json"] = _dump_json(actual_module_ids)
        result["actual_result_or_error"] = format_tool_result(
            execution.tool_result
        )

        if case["expected_outcome"] == "REJECT":
            result["tool_pass"] = "FALSE"
            result["arguments_pass"] = ""
            result["result_pass"] = "FALSE"
            result["overall_status"] = "FAIL"
            return result

        tool_pass = execution.tool_call.name == case["expected_tool"]
        accepted_arguments = _load_json_list(
            case["accepted_arguments_json"],
            "accepted_arguments_json",
            case["case_id"],
        )
        arguments_pass = tool_pass and arguments_match(
            execution.tool_call.name,
            execution.tool_call.arguments,
            accepted_arguments,
        )
        result_pass = tool_pass and _execution_result_is_valid(
            execution,
            expected_module_ids,
        )
        result["tool_pass"] = _pass_text(tool_pass)
        result["arguments_pass"] = _pass_text(arguments_pass)
        result["result_pass"] = _pass_text(result_pass)
        result["overall_status"] = (
            "PASS"
            if tool_pass and arguments_pass and result_pass
            else "FAIL"
        )
        return result
    except (LLMRequestError, ValueError) as error:
        result["actual_result_or_error"] = str(error)

        if _is_infrastructure_error(error):
            result["overall_status"] = "ERROR"
            return result

        if case["expected_outcome"] == "REJECT":
            result["tool_pass"] = "TRUE"
            result["arguments_pass"] = ""
            result["result_pass"] = "TRUE"
            result["overall_status"] = "PASS"
        else:
            result["tool_pass"] = "FALSE"
            result["arguments_pass"] = "FALSE"
            result["result_pass"] = "FALSE"
            result["overall_status"] = "FAIL"

        return result
    finally:
        result["latency_seconds"] = round(
            perf_counter() - started_at,
            3,
        )

        if execution is not None and execution.tool_result.figure is not None:
            from matplotlib import pyplot as plt

            plt.close(execution.tool_result.figure)


def evaluate_dataset(
    df: pd.DataFrame,
    dataset: pd.DataFrame,
    *,
    available_module_ids: list[str],
    client: OllamaChatClient,
    config: OllamaConfig,
    repeats: int = 1,
    progress: Callable[[int, int, dict[str, object]], None] | None = None,
) -> pd.DataFrame:
    if repeats < 1:
        raise ValueError("repeats must be greater than zero")

    total = len(dataset) * repeats
    completed = 0
    results = []

    for run_number in range(1, repeats + 1):
        for case in dataset.to_dict("records"):
            result = evaluate_case(
                df,
                case,
                available_module_ids=available_module_ids,
                client=client,
                config=config,
                run_number=run_number,
            )
            results.append(result)
            completed += 1

            if progress is not None:
                progress(completed, total, result)

    output = pd.DataFrame(results)
    columns = REQUIRED_EVALUATION_COLUMNS.copy()
    columns.insert(2, "run_number")
    return output[columns]


def write_evaluation_results(
    results: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    resolved_path = Path(output_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    results.to_csv(
        resolved_path,
        index=False,
        encoding="utf-8-sig",
    )
    return resolved_path


def summarize_evaluation(results: pd.DataFrame) -> dict[str, int | float]:
    counts = results["overall_status"].value_counts()
    total = len(results)
    passed = int(counts.get("PASS", 0))
    failed = int(counts.get("FAIL", 0))
    errors = int(counts.get("ERROR", 0))

    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "pass_rate": 0.0 if total == 0 else passed / total,
    }
