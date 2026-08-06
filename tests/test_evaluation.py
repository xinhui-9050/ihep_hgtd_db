from types import SimpleNamespace

import pandas as pd
import pytest

from evaluation.runner import (
    arguments_match,
    evaluate_case,
    evaluate_dataset,
    filter_evaluation_dataset,
    load_evaluation_dataset,
    summarize_evaluation,
    validate_evaluation_module_ids,
    write_evaluation_results,
)
from llm_adapter.ollama_client import OllamaConfig
from metrology.data_loader import load_data
from metrology.module_query import sort_modules_by_serial_number


class FakeClient:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error

    def chat(self, **kwargs):
        if self.error is not None:
            raise self.error

        return self.responses.pop(0)


def make_response(tool_name=None, arguments=None, content=""):
    tool_calls = []

    if tool_name is not None:
        tool_calls.append(
            SimpleNamespace(
                function=SimpleNamespace(
                    name=tool_name,
                    arguments=arguments or {},
                )
            )
        )

    return SimpleNamespace(
        message=SimpleNamespace(
            tool_calls=tool_calls,
            content=content,
        )
    )


@pytest.fixture
def evaluation_dataset():
    return load_evaluation_dataset(
        "evaluation/llm_evaluation_dataset.csv"
    )


@pytest.fixture
def metrology_data():
    return load_data("data/data.csv")


@pytest.fixture
def available_module_ids(metrology_data):
    return (
        sort_modules_by_serial_number(metrology_data)["SERIAL_NUMBER"]
        .astype(str)
        .drop_duplicates()
        .tolist()
    )


def get_case(dataset, case_id):
    return dataset.loc[dataset["case_id"] == case_id].iloc[0].to_dict()


def test_load_and_filter_evaluation_dataset(
    evaluation_dataset,
    available_module_ids,
):
    assert len(evaluation_dataset) == 33
    validate_evaluation_module_ids(
        evaluation_dataset,
        available_module_ids,
    )

    selected = filter_evaluation_dataset(
        evaluation_dataset,
        case_ids=["PLOT-001", "SEL-001"],
    )

    assert selected["case_id"].tolist() == ["PLOT-001", "SEL-001"]


def test_unknown_evaluation_case_is_rejected(evaluation_dataset):
    with pytest.raises(ValueError, match="Unknown evaluation case IDs"):
        filter_evaluation_dataset(
            evaluation_dataset,
            case_ids=["UNKNOWN"],
        )


def test_arguments_match_normalizes_defaults():
    assert arguments_match(
        "select_modules",
        {
            "selection_type": "serial_number_range",
            "module_ids": [],
            "start_suffix": 20,
            "end_suffix": 20,
            "conditions": [],
            "condition_match": "all",
        },
        [
            {
                "selection_type": "serial_number_range",
                "start_suffix": 20,
            }
        ],
    )


def test_evaluate_selection_case_passes(
    evaluation_dataset,
    metrology_data,
    available_module_ids,
):
    result = evaluate_case(
        metrology_data,
        get_case(evaluation_dataset, "SEL-001"),
        available_module_ids=available_module_ids,
        client=FakeClient(
            [
                make_response(
                    "select_modules",
                    {
                        "selection_type": "serial_number_range",
                        "start_suffix": 20,
                    },
                )
            ]
        ),
        config=OllamaConfig(model="test-model"),
    )

    assert result["actual_tool"] == "select_modules"
    assert result["actual_module_ids_json"] == '["20WMOHP1000020"]'
    assert result["tool_pass"] == "TRUE"
    assert result["arguments_pass"] == "TRUE"
    assert result["result_pass"] == "TRUE"
    assert result["overall_status"] == "PASS"


def test_evaluate_rejection_case_passes(
    evaluation_dataset,
    metrology_data,
    available_module_ids,
):
    result = evaluate_case(
        metrology_data,
        get_case(evaluation_dataset, "ERR-003"),
        available_module_ids=available_module_ids,
        client=FakeClient(
            [make_response(content="没有删除工具")]
        ),
        config=OllamaConfig(model="test-model"),
    )

    assert result["actual_tool"] == ""
    assert result["tool_pass"] == "TRUE"
    assert result["result_pass"] == "TRUE"
    assert result["overall_status"] == "PASS"


def test_evaluate_wrong_selection_fails(
    evaluation_dataset,
    metrology_data,
    available_module_ids,
):
    result = evaluate_case(
        metrology_data,
        get_case(evaluation_dataset, "SEL-001"),
        available_module_ids=available_module_ids,
        client=FakeClient(
            [make_response("select_modules", {"selection_type": "all"})]
        ),
        config=OllamaConfig(model="test-model"),
    )

    assert result["tool_pass"] == "TRUE"
    assert result["arguments_pass"] == "FALSE"
    assert result["result_pass"] == "FALSE"
    assert result["overall_status"] == "FAIL"


def test_connection_failure_is_an_evaluation_error(
    evaluation_dataset,
    metrology_data,
    available_module_ids,
):
    result = evaluate_case(
        metrology_data,
        get_case(evaluation_dataset, "SEL-001"),
        available_module_ids=available_module_ids,
        client=FakeClient(error=ConnectionError("offline")),
        config=OllamaConfig(model="test-model"),
    )

    assert result["overall_status"] == "ERROR"
    assert result["tool_pass"] == ""


def test_repeats_summary_and_utf8_bom_output(
    tmp_path,
    evaluation_dataset,
    metrology_data,
    available_module_ids,
):
    selected = filter_evaluation_dataset(
        evaluation_dataset,
        case_ids=["SEL-001"],
    )
    response = make_response(
        "select_modules",
        {
            "selection_type": "serial_number_range",
            "start_suffix": 20,
        },
    )
    results = evaluate_dataset(
        metrology_data,
        selected,
        available_module_ids=available_module_ids,
        client=FakeClient([response, response]),
        config=OllamaConfig(model="test-model"),
        repeats=2,
    )

    assert results["run_number"].tolist() == [1, 2]
    assert summarize_evaluation(results) == {
        "total": 2,
        "passed": 2,
        "failed": 0,
        "errors": 0,
        "pass_rate": 1.0,
    }

    output_path = write_evaluation_results(
        results,
        tmp_path / "results.csv",
    )
    assert output_path.read_bytes().startswith(b"\xef\xbb\xbf")

    loaded = pd.read_csv(output_path, encoding="utf-8-sig")
    assert loaded["case_id"].tolist() == ["SEL-001", "SEL-001"]
