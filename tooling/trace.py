from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


TRACE_FIELDS = (
    "Query",
    "Tool",
    "Arguments",
    "Data file",
    "Spec version",
    "Result",
)


class TraceWriteError(RuntimeError):
    pass


def build_request_trace(
    *,
    query: str,
    tool: str | None,
    arguments: dict[str, Any] | None,
    data_file: str,
    spec_version: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    return {
        "Query": query.strip(),
        "Tool": tool,
        "Arguments": arguments,
        "Data file": data_file,
        "Spec version": spec_version,
        "Result": result,
    }


def write_request_trace(
    trace: dict[str, Any],
    output_directory: str | Path,
    *,
    timestamp: datetime | None = None,
    trace_id: str | None = None,
) -> Path:
    if tuple(trace) != TRACE_FIELDS:
        raise TraceWriteError(
            f"Trace fields must be exactly: {', '.join(TRACE_FIELDS)}"
        )

    resolved_timestamp = timestamp or datetime.now(timezone.utc)
    resolved_trace_id = trace_id or uuid4().hex
    filename = (
        resolved_timestamp.astimezone(timezone.utc).strftime(
            "%Y%m%dT%H%M%S.%fZ"
        )
        + f"_{resolved_trace_id}.json"
    )
    directory = Path(output_directory)
    path = directory / filename

    try:
        serialized = json.dumps(
            trace,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        directory.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as destination:
            destination.write(serialized + "\n")
    except (OSError, TypeError, ValueError) as error:
        raise TraceWriteError(
            f"Failed to write request trace: {error}"
        ) from error

    return path
