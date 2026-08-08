from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path

from evaluation.runner import (
    evaluate_dataset,
    filter_evaluation_dataset,
    load_evaluation_dataset,
    summarize_evaluation,
    validate_evaluation_module_ids,
    write_evaluation_results,
)
from llm_adapter.ollama_client import (
    create_ollama_client,
    load_ollama_config,
)
from metrology.data_loader import load_data
from metrology.module_query import sort_modules_by_serial_number


ROOT = Path(__file__).parent
DEFAULT_DATA_PATH = ROOT / "data" / "data.csv"
DEFAULT_DATASET_PATH = (
    ROOT / "evaluation" / "llm_evaluation_dataset.csv"
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the local Qwen LLM evaluation dataset.",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help="Evaluation input CSV.",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA_PATH,
        help="Metrology data CSV.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Result CSV path; defaults to evaluation/results/.",
    )
    parser.add_argument(
        "--case-id",
        nargs="+",
        help="Run only the listed case IDs.",
    )
    parser.add_argument(
        "--priority",
        nargs="+",
        choices=["P0", "P1"],
        help="Run only the selected priorities.",
    )
    parser.add_argument(
        "--category",
        nargs="+",
        choices=[
            "module_selection",
            "module_data",
            "statistics",
            "plot",
            "error_handling",
        ],
        help="Run only the selected categories.",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Number of times to run every selected case.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate inputs without calling Ollama.",
    )
    parser.add_argument(
        "--fail-on-failure",
        action="store_true",
        help="Return exit code 1 when any result is FAIL or ERROR.",
    )
    return parser.parse_args()


def _default_output_path(model: str) -> Path:
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", model)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    return (
        ROOT
        / "evaluation"
        / "results"
        / f"{safe_model}_{timestamp}.csv"
    )


def main() -> int:
    arguments = parse_arguments()

    if arguments.repeats < 1:
        raise ValueError("--repeats must be greater than zero")

    dataset = load_evaluation_dataset(arguments.dataset)
    df = load_data(arguments.data)
    sorted_modules = sort_modules_by_serial_number(df)
    available_module_ids = (
        sorted_modules["SERIAL_NUMBER"]
        .astype(str)
        .drop_duplicates()
        .tolist()
    )
    validate_evaluation_module_ids(dataset, available_module_ids)
    selected_cases = filter_evaluation_dataset(
        dataset,
        case_ids=arguments.case_id,
        priorities=arguments.priority,
        categories=arguments.category,
    )

    if arguments.validate_only:
        print(
            f"Validated {len(selected_cases)} evaluation cases; "
            "Ollama was not called."
        )
        return 0

    config = load_ollama_config()
    client = create_ollama_client(config)
    output_path = arguments.output or _default_output_path(config.model)

    def print_progress(
        completed: int,
        total: int,
        result: dict[str, object],
    ) -> None:
        print(
            f"[{completed}/{total}] {result['case_id']} "
            f"run {result['run_number']}: "
            f"{result['overall_status']} "
            f"({result['latency_seconds']} s)"
        )

    results = evaluate_dataset(
        df,
        selected_cases,
        available_module_ids=available_module_ids,
        client=client,
        config=config,
        repeats=arguments.repeats,
        progress=print_progress,
    )
    written_path = write_evaluation_results(results, output_path)
    summary = summarize_evaluation(results)

    print()
    print(f"Model: {config.model}")
    print(f"Total runs: {summary['total']}")
    print(f"PASS: {summary['passed']}")
    print(f"FAIL: {summary['failed']}")
    print(f"ERROR: {summary['errors']}")
    print(f"Pass rate: {summary['pass_rate']:.1%}")
    print(f"Results: {written_path.resolve()}")

    if arguments.fail_on_failure and (
        summary["failed"] > 0 or summary["errors"] > 0
    ):
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
